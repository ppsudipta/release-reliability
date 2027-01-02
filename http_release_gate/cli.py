"""Check a local HTTP service before promoting a build. Python 3.10+."""
import argparse
import json
import math
import re
import sys
import time
from collections import Counter, deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import replace
from http.client import HTTPConnection, HTTPException, HTTPSConnection

from .artifacts import check_id, compare_files, versioned, write_versioned
from .deadline import DeadlineConnection, DeadlineExceeded
from .lab import LabService, serve
from .phases import PhaseClock, phase_lines, phase_report
from .report import (
    decision_label,
    explain,
    html_report,
    html_suite_report,
    latency,
    markdown_report,
    markdown_suite_report,
    percent,
    readiness_summary,
    warm_up_summary,
)
from .request import (
    Request,
    header_checks,
    item_bound,
    json_pointer,
    parse_error_budget,
    parse_status_codes,
    path,
    reject_constant,
    request_options,
    validate_field_type,
)
from .shape import (
    FIELD_TYPES,
    diff_shapes,
    extract_shape,
    load_shape,
    matches_field_type,
    save_shape,
)
from .suite import assertion, integer, parse_policy, parse_readiness, read_yaml, write_junit

VERSION = "1.2.0"

MAX_BODY = 65536
MAX_WORK_BODY = 1024 * 1024


_MISSING = object()


def _resolve_json_key(data: object, required_key: str) -> object:
    """Resolve a top-level or dot-separated nested JSON key, returning _MISSING if absent."""
    if not isinstance(data, dict):
        return _MISSING
    if required_key in data:
        return data[required_key]
    if "." not in required_key:
        return _MISSING
    current: object = data
    for part in required_key.split("."):
        if not isinstance(current, dict) or part not in current:
            return _MISSING
        current = current[part]
    return current


def _resolve_pointer(data: object, tokens: tuple[str, ...]) -> object:
    """Walk RFC 6901 tokens, returning _MISSING if one leads nowhere."""
    for token in tokens:
        if isinstance(data, dict) and token in data:
            data = data[token]
        elif (isinstance(data, list) and re.fullmatch("0|[1-9][0-9]{0,8}", token)
              and int(token) < len(data)):
            data = data[int(token)]
        else:
            return _MISSING
    return data


def _match_header(values: list[str], actual: object) -> str | None:
    """Compare one response field with a resolved JSON string without exposing either value."""
    if not values:
        return "missing_header"
    if len(values) != 1:
        return "duplicate_header"
    value = values[0].strip(" \t")
    if not value:
        return "missing_header"
    if len(value) > 8192 or not value.isascii() or not value.isprintable():
        return "invalid_header"
    if not isinstance(actual, str):
        return "type_mismatch"
    return None if actual == value else "value_mismatch"


def _make_connection(port: int, request: Request) -> HTTPConnection:
    timeout = request.timeout_ms / 1000
    if request.deadline_ms is not None or request.phase_timings:
        deadline = math.inf if request.deadline_ms is None else request.deadline_ms / 1000
        return DeadlineConnection(port, timeout=timeout, deadline=deadline, tls=request.tls)
    if request.tls:
        return HTTPSConnection("127.0.0.1", port, timeout=timeout, context=request.tls)
    return HTTPConnection("127.0.0.1", port, timeout=timeout)


def probe(port: int, endpoint: str, required_key: str | None = None, *,
          read_body: bool = False, request: Request | None = None,
          connection: HTTPConnection | None = None,
          captured_shape: list[dict] | None = None,
          drift_out: list[str] | None = None,
          invalid_lengths: deque[int] | None = None,
          phases: PhaseClock | None = None) -> str:
    if request is None:
        request = Request()
    owns_connection = connection is None
    if connection is None:
        connection = _make_connection(port, request)
    headers = dict(request.headers)
    headers["Connection"] = "keep-alive" if request.keep_alive and not owns_connection else "close"
    if request.authorization is not None:
        headers["Authorization"] = request.authorization
    method = request.method
    if request.body is not None:
        headers["Content-Type"] = "application/json"
    checks_value = required_key is not None or request.pointer is not None
    needs_json = checks_value or request.shape is not None or request.capture_shape
    if isinstance(connection, DeadlineConnection):
        connection.phases = phases
    try:
        if phases:
            phases.restart()
        connection.request(method, endpoint, body=request.body, headers=headers)
        if phases:
            phases.end("send")
        response = connection.getresponse()
        if phases:
            phases.end("headers")
        if response.status not in request.expected_statuses:
            if not owns_connection:
                response.read(MAX_BODY)
            return f"http_{response.status}"
        if request.content_type or request.required_header:
            mismatch = None
            if request.content_type:
                media = response.headers.get_all("Content-Type", [])
                if len(media) != 1 or media[0].split(";", 1)[0].strip().lower() != request.content_type:
                    mismatch = "content_type_mismatch"
            if request.required_header and request.required_header not in response.headers:
                mismatch = "missing_header"
            if mismatch:
                if not owns_connection:
                    connection.close()
                return mismatch
        if needs_json or read_body:
            limit = MAX_BODY if needs_json else MAX_WORK_BODY
            if phases:
                phases.restart()
            body = response.read(limit + 1)
            if len(body) > limit:
                return "body_too_large"
            if response.length:
                return "truncated_body"
            if phases:
                phases.end("body")
        elif not owns_connection:
            response.read(MAX_BODY)
        if needs_json:
            try:
                data = json.loads(body, parse_constant=reject_constant)
            except (ValueError, RecursionError):
                return "invalid_json"
            if checks_value:
                actual = (_resolve_json_key(data, required_key) if required_key is not None
                          else _resolve_pointer(data, request.pointer or ()))
                if actual is _MISSING:
                    return "missing_key"
                if request.match_header is not None:
                    mismatch = _match_header(response.headers.get_all(request.match_header, []), actual)
                    if mismatch:
                        return mismatch
                if request.expected_type is not None and not matches_field_type(actual, request.expected_type):
                    return "type_mismatch"
                if request.expected:
                    expected = request.expected[0]
                    if type(actual) is not type(expected) or actual != expected:
                        return "value_mismatch"
                if request.min_items is not None or request.max_items is not None:
                    if not isinstance(actual, list):
                        return "not_an_array"
                    if ((request.min_items is not None and len(actual) < request.min_items)
                            or (request.max_items is not None and len(actual) > request.max_items)):
                        if invalid_lengths is not None:
                            invalid_lengths.append(len(actual))
                        return "items_out_of_range"
            if request.capture_shape and captured_shape is not None and not captured_shape:
                captured_shape.append(extract_shape(data))
            if request.shape is not None:
                drifts = diff_shapes(request.shape, extract_shape(data), set(request.ignore_fields))
                if drifts:
                    if drift_out is not None:
                        for item in drifts:
                            if item not in drift_out and len(drift_out) < 10:
                                drift_out.append(item)
                    return "shape_drift"
        return "ok"
    except DeadlineExceeded:
        return "deadline_exceeded"
    except (OSError, HTTPException):
        if not owns_connection:
            connection.close()
        return "transport_error"
    finally:
        if phases and needs_json and "body" in phases.ended_ns:
            phases.end("validate")
        if owns_connection:
            connection.close()


def error_budget(value: str) -> int:
    """Parse percentage points to integer basis points without float rounding."""
    try:
        return parse_error_budget(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def success_impossible(requested: int, successes: int, remaining: int, min_pct: int) -> bool:
    """True when even a perfect finish cannot reach ``min_pct`` of ``requested``.

    Exact integer arithmetic: the best possible final success count is
    ``successes + remaining`` (``remaining`` covers both unstarted and
    in-flight attempts), and it must satisfy
    ``100 * best >= min_pct * requested``. At a 95% minimum over 100
    samples, five failures can still recover (95 successes) and six cannot.
    """
    return 100 * (successes + remaining) < min_pct * requested


def parallel_samples(port, work, key, request, samples, workers, *, invalid_lengths=None,
                     min_pct=None, clocks=None):
    """Run ``samples`` probes on ``workers`` threads, in submission order.

    With ``min_pct`` set, stop scheduling new attempts as soon as success
    is mathematically impossible even if every in-flight and unstarted
    attempt succeeds; in-flight attempts are drained and reported, and
    unstarted attempts are simply absent from the result.
    """
    def attempt(index):
        timing = {} if clocks is None else {"phases": clocks.setdefault(index, PhaseClock())}
        started = time.perf_counter_ns()
        result = probe(port, work, key, read_body=True, request=request, invalid_lengths=invalid_lengths, **timing)
        return index, result, time.perf_counter_ns() - started

    pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="gate-worker")
    try:
        if min_pct is None:
            # The CLI caps this list at 100. Consume in submission order.
            futures = [pool.submit(attempt, i) for i in range(1, samples + 1)]
            return [future.result() for future in futures]
        results = {}
        pending = {}
        next_index = 1
        successes = 0
        stopped = False
        while next_index <= samples or pending:
            while not stopped and next_index <= samples and len(pending) < workers:
                pending[pool.submit(attempt, next_index)] = next_index
                next_index += 1
            if not pending:
                break
            done, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                index, result, elapsed = future.result()
                results[index] = (index, result, elapsed)
                del pending[future]
                successes += result == "ok"
            remaining = len(pending) + (samples - next_index + 1)
            if success_impossible(samples, successes, remaining, min_pct):
                # Drain what is already running; schedule nothing new.
                stopped = True
        return [results[index] for index in sorted(results)]
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def wait_until_ready(port: int, route: str, request: Request, retries: int, delay_ms: int) -> tuple[str, int]:
    """Probe until the first success, retries included: the last outcome and the number of attempts."""
    # Only the work route receives credentials or a body.
    ready_req = Request(tls=request.tls, timeout_ms=request.timeout_ms)
    outcome = probe(port, route, request=ready_req)
    attempts = 1
    while outcome != "ok" and attempts <= retries:
        time.sleep(delay_ms / 1000)
        outcome = probe(port, route, request=ready_req)
        attempts += 1
    return outcome, attempts


def check(port: int, ready: str | None, work: str, samples: int, min_pct: int,
          key: str | None, max_p95_ms: int | None = None, *,
          readiness: str = "skipped",
          request: Request | None = None, ready_retries: int = 0,
          ready_retry_delay_ms: int = 250, concurrency: int = 1,
          max_p99_ms: int | None = None, error_bps: int | None = None,
          stop_when_impossible: bool = False, warm_up: int = 0) -> dict:
    if request is None:
        request = Request()
    # A suite probes once for all of its endpoints and hands the outcome in.
    if ready is not None:
        readiness, _ = wait_until_ready(port, ready, request, ready_retries, ready_retry_delay_ms)
    healthy = readiness in ("ok", "skipped")
    warm_outcomes: Counter[str] = Counter()
    warm_durations: list[int] = []
    while healthy and len(warm_durations) < warm_up:
        started = time.perf_counter_ns()
        result = probe(port, work, key, read_body=True, request=request)
        warm_durations.append(time.perf_counter_ns() - started)
        warm_outcomes[result] += 1
        healthy = result == "ok"
    results: Counter[str] = Counter()
    failures = []
    durations = []
    captured_shape: list[dict] = []
    drift_lines: list[str] = []
    probe_kwargs: dict = {}
    # Workers append at most one count per attempt. Never retain array contents.
    invalid_lengths: deque[int] = deque()
    clocks: dict[int, PhaseClock] = {}
    if request.min_items is not None or request.max_items is not None:
        probe_kwargs["invalid_lengths"] = invalid_lengths
    if request.capture_shape:
        probe_kwargs["captured_shape"] = captured_shape
    if request.shape is not None:
        probe_kwargs["drift_out"] = drift_lines
    if healthy and concurrency > 1:
        for index, result, elapsed in parallel_samples(
                port, work, key, request, samples, concurrency,
                invalid_lengths=invalid_lengths,
                min_pct=min_pct if stop_when_impossible else None,
                clocks=clocks if request.phase_timings else None):
            durations.append(elapsed)
            results[result] += 1
            if result != "ok":
                failures.append({"request": index, "outcome": result})
    elif healthy:
        conn = _make_connection(port, request) if request.keep_alive else None
        try:
            for index in range(1, samples + 1):
                if request.phase_timings:
                    probe_kwargs["phases"] = clocks[index] = PhaseClock()
                started = time.perf_counter_ns()
                if conn is not None:
                    result = probe(port, work, key, read_body=True, request=request, connection=conn, **probe_kwargs)
                    if result == "transport_error":
                        conn = _make_connection(port, request)
                else:
                    result = probe(port, work, key, read_body=True, request=request, **probe_kwargs)
                durations.append(time.perf_counter_ns() - started)
                results[result] += 1
                if result != "ok":
                    failures.append({"request": index, "outcome": result})
                if stop_when_impossible and success_impossible(
                        samples, results["ok"], samples - index, min_pct):
                    break
        finally:
            if conn is not None:
                conn.close()
    total = sum(results.values())
    # Nearest rank, using every work attempt including failures. Exclude readiness.
    p95_ns = sorted(durations)[(95 * total - 1) // 100] if total else None
    slow = (
        max_p95_ms is not None
        and p95_ns is not None
        and p95_ns > max_p95_ms * 1_000_000
    )
    p99_ns = sorted(durations)[(99 * total - 1) // 100] if total and max_p99_ms is not None else None
    tail_slow = max_p99_ms is not None and p99_ns is not None and p99_ns > max_p99_ms * 1_000_000
    early_stopped = stop_when_impossible and 0 < total < samples
    if error_bps is None:
        # An early stop is judged against the requested sample size: the
        # unstarted samples are skipped, never counted as failures, but
        # the threshold they made unreachable still blocks.
        denominator = samples if early_stopped else total
        over_budget = 100 * results["ok"] < min_pct * denominator
        minimum_pct: int | float = min_pct
    else:
        over_budget = 10000 * (total - results["ok"]) > error_bps * total
        minimum_pct = (10000 - error_bps) / 100
    passed = total > 0 and not (over_budget or slow or tail_slow)
    report: dict[str, object] = {
        "decision": "pass" if passed else "block",
        "port": port,
        "ready": readiness,
              "samples": total, "minimum_pct": minimum_pct,
              "error_pct": round(100 * (total - results["ok"]) / total, 2) if total else None,
              "p95_ms": p95_ns / 1_000_000 if p95_ns is not None else None, "max_p95_ms": max_p95_ms,
              "latency_exceeded": slow,
              "durations_ms": [ns / 1_000_000 for ns in durations],
              "success_pct": round(100 * results["ok"] / total, 2) if total else None,
              "outcomes": dict(results), "failures": failures}
    if concurrency > 1:
        report["concurrency"] = concurrency
    if request.deadline_ms is not None:
        report["deadline_ms"] = request.deadline_ms
    if request.phase_timings:
        report["phases"] = phase_report([clocks[index] for index in sorted(clocks)])
    if stop_when_impossible:
        report.update(requested_samples=samples, completed_samples=total,
                      skipped_samples=samples - total, early_stopped=early_stopped,
                      partial=early_stopped)
        if early_stopped:
            report["reason"] = "success_impossible"
    if warm_up:
        report["warm_up"] = {"requested": warm_up, "completed": len(warm_durations),
                             "outcomes": dict(warm_outcomes),
                             "durations_ms": [ns / 1_000_000 for ns in warm_durations]}
        if warm_durations and not healthy:
            report["reason"] = "warm_up_failed"
    if max_p99_ms is not None:
        report.update(p99_ms=p99_ns / 1_000_000 if p99_ns is not None else None,
                      max_p99_ms=max_p99_ms, p99_exceeded=tail_slow)
    if error_bps is not None:
        report.update(max_error_pct=error_bps / 100, error_budget_exceeded=over_budget)
    if invalid_lengths:
        report["array_bounds"] = {"min_items": request.min_items, "max_items": request.max_items,
                                  "failed_min": min(invalid_lengths), "failed_max": max(invalid_lengths)}
    if drift_lines:
        report["drift"] = drift_lines
    if captured_shape:
        report["captured_shape"] = captured_shape[0]
    return report


def compare(baseline, candidate, max_drop_pp, max_p95_increase_ms=None):
    """Compare equal sample sizes with integer arithmetic, before rounding for display."""
    report = {**candidate, "baseline": baseline, "drop_pp": None, "max_drop_pp": max_drop_pp}
    if max_p95_increase_ms is not None:
        report.update(max_p95_increase_ms=max_p95_increase_ms, p95_delta_ms=None)
        if baseline["p95_ms"] is not None and candidate["p95_ms"] is not None:
            delta_ns = round(candidate["p95_ms"] * 1_000_000) - round(baseline["p95_ms"] * 1_000_000)
            report["p95_delta_ms"] = delta_ns / 1_000_000
            if candidate["decision"] == "pass" and delta_ns > max_p95_increase_ms * 1_000_000:
                report.update(decision="block", reason="p95_increase")
    if baseline["decision"] != "pass":
        report.update(decision="block", reason="baseline")
    elif candidate["samples"]:
        count = candidate["samples"]
        if baseline["samples"] != count:
            raise ValueError("baseline and candidate must have the same sample size")
        difference = baseline["outcomes"]["ok"] - candidate["outcomes"].get("ok", 0)
        report["drop_pp"] = round(100 * difference / count, 2)
        if candidate["decision"] == "pass" and 100 * difference > max_drop_pp * count:
            report.update(decision="block", reason="drop")
    return report


def render(report):
    outcomes = ", ".join(f"{n} {name}" for name, n in sorted(report["outcomes"].items()))
    pct = report["success_pct"]
    result = "skipped" if pct is None else f"{pct:g}% ({outcomes})"
    prefix = (f"Baseline    {percent(report['baseline'])} · p95 {latency(report['baseline'])}\n"
              if "baseline" in report else "")
    errors = "skipped" if pct is None else f"{report['error_pct']:g}%"
    extra = ""
    if "p95_delta_ms" in report:
        value = "skipped" if report["p95_delta_ms"] is None else f"{report['p95_delta_ms']:+} ms"
        extra += f"p95 change  {value} (allowed +{report['max_p95_increase_ms']} ms)\n"
    if "concurrency" in report:
        extra += f"Workers     {report['concurrency']}\n"
    if "deadline_ms" in report:
        extra += f"Deadline    {report['deadline_ms']} ms for each attempt\n"
    if "warm_up" in report:
        extra += f"Warm-up     {warm_up_summary(report)}\n"
    if "p99_ms" in report:
        value = "skipped" if report["p99_ms"] is None else f"{report['p99_ms']} ms"
        extra += f"p99         {value} (limit {report['max_p99_ms']} ms)\n"
    if "max_error_pct" in report:
        extra += f"Error limit {report['max_error_pct']}%\n"
    if report.get("early_stopped"):
        extra += (f"Stopped     early: {report['completed_samples']} of "
                  f"{report['requested_samples']} samples completed, "
                  f"{report['skipped_samples']} skipped (statistics are partial)\n")
    phases = phase_lines(report) if "phases" in report else ""
    return prefix + extra + (f"Readiness   {report['ready']}\n"
            f"Requests    {result}\n"
            f"Error rate  {errors}\n"
            f"p95         {latency(report)}\n{phases}"
            f"Minimum     {report['minimum_pct']}%\n"
            f"Decision    {decision_label(report)}\n"
            f"Reason      {explain(report)}")


def _exposition(families):
    """Write each metric family once, with its metadata before all of its samples."""
    lines = []
    for name, help_text, samples in families:
        metric = "release_check_" + name
        lines.extend([f"# HELP {metric} {help_text}", f"# TYPE {metric} gauge"])
        lines.extend(f"{metric}{labels} {value}" for labels, value in samples)
    return "\n".join(lines)


def prometheus_suite(suite):
    """A gauge snapshot of one suite. The only label is an endpoint's position in the policy."""
    rows = [(f'{{endpoint="{index}"}}', row) for index, row in enumerate(suite["endpoints"], 1)]
    ready = ([("ready", "One for HTTP 200, zero for failure, NaN when skipped.",
               [("", int(suite["readiness"]["outcome"] == "ok"))])] if "readiness" in suite else [])
    return _exposition([
        ("passed", "One if the last release check passed.", [("", int(suite["decision"] == "pass"))]),
        *ready,
        ("endpoint_passed", "One if this policy entry passed its last check.",
         [(label, int(row["decision"] == "pass")) for label, row in rows]),
        ("endpoint_success_ratio", "Fraction of requests that passed for this policy entry.",
         [(label, row["outcomes"].get("ok", 0) / row["samples"] if row["samples"] else "NaN") for label, row in rows]),
        ("endpoint_p95_seconds", "Nearest-rank p95 of request durations in seconds for this policy entry.",
         [(label, row["p95_ms"] / 1000 if row["samples"] else "NaN") for label, row in rows]),
        ("timestamp_seconds", "Unix time when the latest check finished.", [("", int(time.time()))]),
    ])


def prometheus(report):
    """A gauge snapshot of one run. Never emit paths, response data or user labels."""
    gauges = [
        ("passed", "One if the last release check passed.", int(report["decision"] == "pass")),
        ("ready", "One for HTTP 200, zero for failure, NaN when skipped.",
         "NaN" if report["ready"] == "skipped" else int(report["ready"] == "ok")),
        ("requests", "Work requests in the last check.", report["samples"]),
        ("failures", "Failed work requests in the last check.",
         report["samples"] - report["outcomes"].get("ok", 0)),
        ("success_ratio", "Fraction of work requests that passed.",
         report["outcomes"].get("ok", 0) / report["samples"] if report["samples"] else "NaN"),
        ("minimum_ratio", "Minimum required success fraction.", report["minimum_pct"] / 100),
        ("p95_seconds", "Nearest-rank p95 of work probe durations in seconds.",
         report["p95_ms"] / 1000 if report["samples"] else "NaN"),
        ("timestamp_seconds", "Unix time when the latest check finished.", int(time.time())),
    ]
    if report["max_p95_ms"] is not None:
        gauges.append(("max_p95_seconds", "Maximum allowed p95 in seconds.", report["max_p95_ms"] / 1000))
    if "baseline" in report:
        ref = report["baseline"]
        ratio = ref["outcomes"].get("ok", 0) / ref["samples"] if ref["samples"] else "NaN"
        gauges.append(("baseline_ratio", "Fraction of successful baseline requests.", ratio))
    return _exposition([(name, help_text, [("", value)]) for name, help_text, value in gauges])


def gate_exit(decision: str, report_only: bool) -> int:
    """Only a completed gate decision can be advisory. Errors still exit 2."""
    if decision == "pass":
        return 0
    if report_only:
        print("Warning: HTTP Release Gate would block this build (report-only mode).", file=sys.stderr)
        return 0
    return 1


def run_suite(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    allowed = {"config", "format", "junit", "html", "json_report", "https", "ca_file", "method",
               "interactive", "keep_alive", "report_only", "ignore_field"}
    disallowed = any(
        v is not None and v is not False and v != []
        and not (k == "ready_retries" and v == 0)
        and not (k == "ready_retry_delay_ms" and v == 250)
        for k, v in vars(args).items() if k not in allowed
    )
    if disallowed or args.ignore_field or args.method != "GET":
        parser.error("--config supports GET, HTTPS, JUnit, HTML, keep-alive and text, JSON, markdown or Prometheus output")
    try:
        policy = read_yaml(args.config)
        args.port, endpoints = parse_policy(policy)
        ready = parse_readiness(policy)
        base = request_options(args)
    except ValueError as exc:
        parser.error(str(exc))
    readiness, attempts, summary = "skipped", 0, ""
    if ready is not None:
        readiness, attempts = wait_until_ready(args.port, ready.route, replace(base, timeout_ms=ready.timeout),
                                               ready.retries, ready.delay_ms)
        summary = readiness_summary(readiness, attempts)
    reports = []
    for endpoint in endpoints:
        request = replace(base, timeout_ms=endpoint.timeout, expected=endpoint.expected,
                          expected_statuses=endpoint.expected_statuses, keep_alive=args.keep_alive,
                          content_type=endpoint.content_type, required_header=endpoint.required_header,
                          min_items=endpoint.min_items, max_items=endpoint.max_items,
                          expected_type=endpoint.expected_type)
        report = check(args.port, None, endpoint.route, endpoint.samples, endpoint.minimum,
                       endpoint.key, endpoint.budget, readiness=readiness, request=request,
                       max_p99_ms=endpoint.max_p99_ms, error_bps=endpoint.max_error_bps)
        if endpoint.name is not None:
            report["name"] = endpoint.name
        if args.report_only:
            report["enforced"] = False
        report["explanation"] = explain(report)
        reports.append(report)
    passed = all(r["decision"] == "pass" for r in reports)
    decision = "pass" if passed else "block"
    suite: dict[str, object] = {"decision": decision, "endpoints": reports}
    if ready is not None:
        suite["readiness"] = {"outcome": readiness, "attempts": attempts, "explanation": summary}
    if args.report_only:
        suite["enforced"] = False
    if args.junit is not None:
        try:
            write_junit(args.junit, reports, suite.get("readiness"))
        except OSError:
            parser.error("cannot create JUnit report")
    if args.html:
        try:
            with open(args.html, "x", encoding="utf-8") as file:
                file.write(html_suite_report(suite))
        except OSError as exc:
            parser.error(f"cannot write report: {exc}")
    _save_json_report(args, parser, suite)
    if args.format == "markdown":
        print(markdown_suite_report(suite))
    elif args.format == "prometheus":
        print(prometheus_suite(suite))
    elif args.format == "text" or (args.format is None and sys.stdout.isatty()):
        if summary:
            print(summary)
        for i, report in enumerate(reports, 1):
            label = f"Endpoint {i} ({report['name']})" if "name" in report else f"Endpoint {i}"
            print(f"{label}\n{render(report)}")
        print("Overall", decision_label(suite))
    else:
        print(json.dumps(versioned(suite, args) if args.format == "json-v1" else suite, sort_keys=True))
    return gate_exit(decision, args.report_only)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     epilog="Use review to compare policies offline, evaluate to check saved k6 data, "
                                     "audit to record what a review examined, "
                                     "init to generate YAML, --validate-config FILE to validate "
                                            "offline, or compare BASELINE CANDIDATE for saved reports, or reconcile JSON JUNIT.")
    parser.add_argument("--version", action="version", version=f"http-release-gate {VERSION}")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--config", metavar="YAML", help="check a list of local GET endpoints")
    parser.add_argument("--timeout-ms", type=int, help="socket timeout in milliseconds (default 2000)")
    parser.add_argument("--deadline-ms", type=int,
                        help="end each attempt on one GET --route after this many milliseconds in total")
    parser.add_argument("--expect-type", choices=FIELD_TYPES, help="required JSON type for --require-key")
    parser.add_argument("--expect-json", help="exact JSON scalar for --require-key or --json-pointer")
    parser.add_argument("--expect-content-type", help="required media type without parameters")
    parser.add_argument("--require-header", help="require one response header by name")
    parser.add_argument("--max-p95-increase-ms", type=int, help="allowed p95 increase over the baseline")
    parser.add_argument("--expect-status", help="comma-separated expected HTTP status codes (default 200)")
    parser.add_argument("--junit", metavar="FILE", help="write a new JUnit XML report")
    parser.add_argument("--json-report", metavar="FILE", help="write a new json-v1 report, refusing to overwrite")
    parser.add_argument("--check-id", metavar="ID",
                        help="optional bounded non-sensitive label for single-check json-v1 reports")
    parser.add_argument("--report-only", action="store_true",
                        help="warn and exit 0 for a block, retaining the decision and all errors")
    mode.add_argument("--port", type=int, help="port on 127.0.0.1")
    mode.add_argument("--demo", choices=["healthy", "regression", "login", "drift"],
                      help="login returns HTML when JSON is expected")
    mode.add_argument("--interactive", action="store_true", help="choose a demo in the terminal")
    parser.add_argument("--baseline-port", type=int, help="sample a reference build on another local port")
    parser.add_argument("--max-drop-pp", type=int, help="allowed drop in percentage points (default 0)")
    parser.add_argument("--html", metavar="FILE", help="write a new standalone report, refusing to overwrite")
    parser.add_argument("--route", type=path, help="sample one route without a readiness probe")
    parser.add_argument("--ready", type=path, help="readiness GET path (default /ready)")
    parser.add_argument("--work", type=path, help="work path (default /work)")
    parser.add_argument("--ready-retries", type=int, default=0,
                        help="retry failed readiness probes up to N times (0-30, default 0)")
    parser.add_argument("--ready-retry-delay-ms", type=int, default=250,
                        help="delay between readiness retries in milliseconds (50-5000, default 250)")
    parser.add_argument("--keep-alive", action="store_true",
                        help="reuse one TCP/TLS connection across sequential work samples")
    parser.add_argument("--https", action="store_true", help="verify HTTPS on 127.0.0.1")
    parser.add_argument("--ca-file", help="CA bundle for HTTPS, in PEM format")
    parser.add_argument("--auth-env", metavar="NAME", help="environment variable holding the Authorization header")
    parser.add_argument("--header-env", action="append", default=[], metavar="NAME=VARIABLE",
                        help="set a work request header from an environment variable (repeatable)")
    parser.add_argument("--method", choices=["GET", "HEAD", "POST"], default="GET")
    parser.add_argument("--json-env", metavar="NAME", help="environment variable holding a repeatable JSON POST body")
    parser.add_argument("--samples", type=int, help="1 to 100 requests (default 20 GET/HEAD or 1 POST)")
    parser.add_argument("--warm-up", type=int, metavar="N",
                        help="send 0-20 unmeasured requests before the samples of a single GET check (default 0)")
    parser.add_argument("--phase-timings", action="store_true",
                        help="add the time of each phase, from connecting to validating, to JSON and text")
    parser.add_argument("--concurrency", type=int, help="1-8 workers for a single local GET route")
    parser.add_argument("--max-p99-ms", type=int, help="maximum nearest-rank p99 in milliseconds")
    parser.add_argument("--max-error-pct", type=error_budget, metavar="PERCENT",
                        help="0 to 99.99 percent, replaces --min-pct")
    parser.add_argument("--min-pct", type=int)
    parser.add_argument("--stop-when-impossible", action="store_true",
                        help="stop scheduling samples once --min-pct is mathematically "
                             "unreachable (single check; not with p95/p99/error budgets)")
    parser.add_argument("--max-p95-ms", type=int, help="block if p95 work duration exceeds this many milliseconds")
    parser.add_argument("--require-key", help="require a top-level or dot-path JSON key on work responses")
    parser.add_argument("--json-pointer", metavar="POINTER",
                        help="require an RFC 6901 path such as /items/0/state on one --route")
    parser.add_argument("--match-header", action="append", metavar="NAME",
                        help="require one response header to equal the string at --json-pointer")
    parser.add_argument("--min-items", type=int, help="require the --require-key JSON array to have at least N items")
    parser.add_argument("--max-items", type=int, help="require the --require-key JSON array to have at most N items")
    parser.add_argument("--save-shape", metavar="FILE", help="save JSON response field names and types (no values)")
    parser.add_argument("--check-shape", metavar="FILE", help="block if response removes fields or changes types")
    parser.add_argument("--ignore-field", action="append", default=[], metavar="PATH",
                        help="ignore a field path during --check-shape (repeatable)")
    parser.add_argument("--format", choices=["json", "json-v1", "text", "prometheus", "markdown"])
    return parser


def _save_json_report(args, parser, report):
    if args.json_report is not None:
        try:
            write_versioned(args.json_report, report, args)
        except OSError:
            parser.error("cannot create JSON report")


def _emit_single_output(args: argparse.Namespace, parser: argparse.ArgumentParser, report: dict) -> None:
    if args.junit is not None:
        try:
            write_junit(args.junit, [report])
        except OSError:
            parser.error("cannot create JUnit report")
    if args.html:
        try:
            with open(args.html, "x", encoding="utf-8") as file:
                file.write(html_report(report))
        except OSError as exc:
            parser.error(f"cannot write report: {exc}")

    _save_json_report(args, parser, report)
    fmt = args.format or ("text" if sys.stdout.isatty() else "json")
    if fmt == "prometheus":
        print(prometheus(report))
    elif fmt == "markdown":
        print(markdown_report(report))
    elif fmt == "text":
        print(render(report))
    else:
        print(json.dumps(versioned(report, args) if fmt == "json-v1" else report, sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["reconcile"]:
        from .reconcile import main as reconcile
        return reconcile(argv[1:])
    if argv[:1] == ["compare"]:
        return compare_files(argv[1:])
    if argv[:1] in (["review"], ["evaluate"]):
        from .review import evaluate
        from .review import main as review
        return (evaluate if argv[0] == "evaluate" else review)(argv[1:])
    if argv[:1] == ["audit"]:
        from .audit import main as audit
        return audit(argv[1:])
    if argv[:1] == ["init"]:
        from .setup_policy import generate
        return generate(argv[1:])
    if any(arg.split("=", 1)[0] == "--validate-config" for arg in argv):
        from .setup_policy import validate
        return validate(argv)
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.config is not None:
        return run_suite(args, parser)
    if args.max_error_pct is not None and args.min_pct is not None:
        parser.error("choose --max-error-pct or --min-pct")
    if args.stop_when_impossible and (
            args.max_error_pct is not None or args.max_p95_ms is not None
            or args.max_p99_ms is not None or args.baseline_port is not None
            or args.demo == "drift" or args.interactive):
        parser.error("--stop-when-impossible needs a single check without "
                     "p95, p99 or error-budget limits")
    if args.max_p99_ms is not None and not 1 <= args.max_p99_ms <= 3600000:
        parser.error("max-p99-ms must be between 1 and 3600000")
    if (args.max_error_pct is not None or args.max_p99_ms is not None) and (
        args.baseline_port is not None or args.demo == "drift" or args.interactive
    ):
        parser.error("p99 and error budgets require a single check")
    if args.check_id is not None:
        if args.baseline_port is not None or args.demo == "drift" or args.interactive:
            parser.error("--check-id requires a single check")
        try:
            check_id(args.check_id)
        except ValueError as exc:
            parser.error(str(exc))
    if args.min_pct is None:
        args.min_pct = 95
    if args.route:
        if args.work or args.ready:
            parser.error("use --route alone or specify --ready and --work")
        if args.ready_retries or args.ready_retry_delay_ms != 250:
            parser.error("readiness retries need --ready and --work instead of --route")
        args.work = args.route
    else:
        args.ready = args.ready or "/ready"
        args.work = args.work or "/work"
    if args.samples is None:
        args.samples = 1 if args.method == "POST" else 20
    if args.port is not None and not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    if not 1 <= args.samples <= 100 or not 1 <= args.min_pct <= 100:
        parser.error("samples and min-pct must each be between 1 and 100")
    if args.warm_up is not None and not 0 <= args.warm_up <= 20:
        parser.error("warm-up must be between 0 and 20")
    if args.warm_up and (args.method != "GET" or args.baseline_port is not None
                         or args.demo == "drift" or args.interactive):
        parser.error("--warm-up needs a single GET check")
    if args.concurrency is not None:
        if not 1 <= args.concurrency <= min(args.samples, 8):
            parser.error("concurrency must be 1-8 and cannot exceed samples")
        if args.concurrency > 1 and (
                not args.route or args.method != "GET" or args.keep_alive
                or args.baseline_port is not None or args.save_shape is not None or args.check_shape is not None):
            parser.error("multiple workers need one GET --route without keep-alive, baseline or shape files")
    if args.max_p95_ms is not None and args.max_p95_ms <= 0:
        parser.error("max-p95-ms must be a positive integer")
    if not 0 <= args.ready_retries <= 30:
        parser.error("ready-retries must be between 0 and 30")
    if not 50 <= args.ready_retry_delay_ms <= 5000:
        parser.error("ready-retry-delay-ms must be between 50 and 5000")
    if args.ready == args.work or args.require_key == "":
        parser.error("choose different paths and a nonempty key if used")
    try:
        timeout = integer(args.timeout_ms if args.timeout_ms is not None else 2000, "timeout-ms", 60000)
        if args.deadline_ms is not None:
            integer(args.deadline_ms, "deadline-ms", 3600000)
            if not args.route or args.method != "GET" or args.keep_alive:
                parser.error("--deadline-ms needs one GET --route without --keep-alive")
        if args.json_pointer is not None and (not args.route or args.require_key is not None):
            parser.error("--json-pointer needs --route and cannot be combined with --require-key")
        if args.expect_json is not None and not args.require_key and args.json_pointer is None:
            parser.error("--expect-json requires --require-key or --json-pointer")
        for flag, bound in (("--min-items", args.min_items), ("--max-items", args.max_items)):
            if bound is not None:
                item_bound(bound, flag)
        if (args.min_items is not None or args.max_items is not None) and not args.require_key:
            parser.error("--min-items and --max-items require --require-key")
        if (args.min_items is not None or args.max_items is not None) and args.expect_json is not None:
            parser.error("--expect-json checks a scalar and cannot be combined with array bounds")
        if args.min_items is not None and args.max_items is not None and args.min_items > args.max_items:
            parser.error("--min-items cannot be greater than --max-items")
        expected = assertion(args.expect_json) if args.expect_json is not None else ()
        if args.expect_type is not None:
            validate_field_type(args.expect_type, args.require_key, expected, args.min_items, args.max_items)
        media, header = header_checks(args.expect_content_type, args.require_header)
        expected_statuses = parse_status_codes(args.expect_status) if args.expect_status is not None else (200,)
        if args.save_shape and args.check_shape:
            parser.error("use either --save-shape or --check-shape, not both")
        if args.ignore_field and not args.check_shape:
            parser.error("--ignore-field requires --check-shape")
        expected_shape = load_shape(args.check_shape) if args.check_shape else None
        request = replace(request_options(args), timeout_ms=timeout, deadline_ms=args.deadline_ms, expected=expected,
                          content_type=media, required_header=header,
                          expected_statuses=expected_statuses, shape=expected_shape,
                          ignore_fields=tuple(args.ignore_field), capture_shape=bool(args.save_shape),
                          min_items=args.min_items, max_items=args.max_items, expected_type=args.expect_type,
                          pointer=json_pointer(args.json_pointer) if args.json_pointer is not None else None,
                          phase_timings=args.phase_timings)
    except ValueError as exc:
        parser.error(str(exc))
    if args.interactive:
        print("Choose a demo   1. Healthy   2. Three HTTP 503s   3. HTML login page   4. Compare two builds", file=sys.stderr)
        args.demo = {"1": "healthy", "2": "regression", "3": "login", "4": "drift"}.get(sys.stdin.readline().strip())
        if not args.demo:
            parser.error("enter 1, 2, 3 or 4")

    if args.baseline_port is not None and (
            args.demo or not 1 <= args.baseline_port <= 65535 or args.port == args.baseline_port):
        parser.error("choose a different baseline port (1-65535) with --port")
    if args.max_p95_increase_ms is not None and (
            args.max_p95_increase_ms < 0 or not (args.baseline_port or args.demo == "drift")):
        parser.error("--max-p95-increase-ms needs a comparison and a nonnegative limit")
    if args.max_drop_pp is not None and (
            not 0 <= args.max_drop_pp <= 100 or (not args.baseline_port and args.demo != "drift")):
        parser.error("--max-drop-pp requires a comparison and must be 0-100")
    if args.demo == "login" and args.require_key is None:
        args.require_key = "products"

    def measure(port: int) -> dict:
        return check(port, args.ready, args.work, args.samples, args.min_pct, args.require_key,
                     args.max_p95_ms, request=request, ready_retries=args.ready_retries,
                     ready_retry_delay_ms=args.ready_retry_delay_ms,
                     concurrency=args.concurrency or 1, max_p99_ms=args.max_p99_ms, error_bps=args.max_error_pct,
                     stop_when_impossible=args.stop_when_impossible, warm_up=args.warm_up or 0)

    def simulate(scenario: str) -> dict:
        service = LabService()
        service.activate(scenario)
        with serve(service) as base:
            return measure(int(base.rsplit(":", 1)[1]))

    if args.demo:
        baseline = simulate("healthy") if args.demo == "drift" else None
        report = simulate(args.demo)
        report["demo"] = args.demo
    else:
        baseline = measure(args.baseline_port) if args.baseline_port else None
        report = measure(args.port)
    if baseline is not None:
        report = compare(baseline, report, args.max_drop_pp or 0, args.max_p95_increase_ms)
    captured = report.pop("captured_shape", None)
    if args.save_shape:
        if captured is None:
            parser.error("could not capture a JSON response shape")
        try:
            save_shape(args.save_shape, captured)
        except OSError as exc:
            parser.error(f"cannot write shape file: {exc}")
        print(f"Saved response shape to {args.save_shape}. Review field names before committing.", file=sys.stderr)
    report["explanation"] = explain(report)
    if args.report_only:
        report["enforced"] = False
    _emit_single_output(args, parser, report)
    return gate_exit(report["decision"], args.report_only)


if __name__ == "__main__":
    raise SystemExit(main())
