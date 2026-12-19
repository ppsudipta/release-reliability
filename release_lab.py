"""Loopback-only HTTP release gate: no cloud, credentials, or dependencies."""
from __future__ import annotations

import argparse
import json
from contextlib import contextmanager
from fractions import Fraction
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, build_opener

TARGET = Fraction(95, 100)
REQUESTS = 20


class LabService:
    """Synthetic fault injection, deliberately separate from real deployment."""
    def __init__(self):
        self.release = "stable"
        self.requests = 0

    def activate(self, release: str):
        if release not in {"stable", "healthy", "regression"}:
            raise ValueError("Unknown release")
        self.release = release
        self.requests = 0

    def status(self, path: str) -> int:
        if path in {"/live", "/ready"}:
            return 200
        if path != "/work":
            return 404
        self.requests += 1
        # Readiness stays green while intermittent workload requests fail.
        return 503 if self.release == "regression" and self.requests in {4, 9, 14} else 200


@contextmanager
def serve(service: LabService):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            status = service.status(self.path)
            body = json.dumps({"status": status}).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        worker.join()
        server.server_close()


def request_status(base: str, path: str) -> int:
    # Disable environment proxies; requests never leave the loopback server.
    opener = build_opener(ProxyHandler({}))
    try:
        with opener.open(base + path, timeout=2) as response:
            return response.status
    except HTTPError as error:
        return error.code
    except (URLError, TimeoutError, OSError):
        return 0


def evaluate(statuses: list[int], ready: int, target: Fraction = TARGET) -> dict:
    if not statuses or not 0 < target <= 1:
        raise ValueError("Require requests and an availability target in (0, 1]")
    failures = sum(not 200 <= status < 300 for status in statuses)
    total = len(statuses)
    allowed = (1 - target) * total
    # Compare integers/rationals, not rounded percentage displays.
    return {
        "requests": total,
        "failed": failures,
        "success_pct": round(100 * (total - failures) / total, 2),
        "allowed_failures": allowed.numerator // allowed.denominator,
        "ready": ready == 200,
        "pass": ready == 200 and failures <= allowed,
    }


def measure(base: str) -> dict:
    ready = request_status(base, "/ready")
    return evaluate([request_status(base, "/work") for _ in range(REQUESTS)], ready)


def run(scenario: str) -> dict:
    if scenario not in {"healthy", "regression"}:
        raise ValueError("Unknown scenario")
    service = LabService()
    with serve(service) as base:
        baseline = measure(base)
        result = {"scenario": scenario, "sample_target_pct": 95, "baseline": baseline}
        if not baseline["pass"]:
            return {**result, "decision": "abort_baseline", "recovery_verified": False}

        service.activate(scenario)
        candidate = measure(base)
        result["candidate"] = candidate
        if candidate["pass"]:
            return {**result, "decision": "promote", "recovery_verified": None}

        service.activate("stable")
        recovery = measure(base)
        return {
            **result,
            "decision": "rollback",
            "recovery": recovery,
            "recovery_verified": recovery["pass"],
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=["healthy", "regression"], default="regression")
    args = parser.parse_args()
    result = run(args.scenario)
    print(json.dumps(result, indent=2))
    expected = "promote" if args.scenario == "healthy" else "rollback"
    return int(result["decision"] != expected or result["recovery_verified"] is False)


if __name__ == "__main__":
    raise SystemExit(main())
