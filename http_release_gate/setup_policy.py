"""Local-only policy generation. Nothing in an imported spec becomes executable code."""
import argparse
import re
import sys
from collections import Counter
from pathlib import Path

from .review import decode
from .suite import load_policy, parse_policy, read_yaml

_COLLECTION = re.compile(r"https?://schema\.(get)?postman\.com/json/collection/v2\.1\.\d+/.*")
# Any other header may carry a key.
_PLAIN_HEADERS = {"accept", "accept-encoding", "accept-language", "cache-control", "content-type", "user-agent"}

_WORKFLOW = """name: HTTP release checks
on: [pull_request, workflow_dispatch]
permissions:
  contents: read
jobs:
  test:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7
        with:
          persist-credentials: false
      - uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7
        with:
          python-version: '3.12'
      - run: python -m pip install http-release-gate==1.2.0
      - run: http-release-gate --validate-config gate.yml
      # Add a script that starts your local test API and waits until it is ready.
      - name: Start API
        if: hashFiles('.github/scripts/start-api.sh') != ''
        run: bash .github/scripts/start-api.sh
      - name: Preview release policy
        if: hashFiles('.github/scripts/start-api.sh') != ''
        uses: ppsudipta/HTTP-Release-Gate@v1.2.0
        with:
          config: gate.yml
          enforce: 'false'
      - name: Explain validation-only run
        if: hashFiles('.github/scripts/start-api.sh') == ''
        run: echo "::notice::Policy validated. Add .github/scripts/start-api.sh to run live checks."
"""


def literal(route):
    return (re.fullmatch(r"/[A-Za-z0-9._~/+-]*", route) and "//" not in route
            and not any(part in {".", ".."} for part in route.split("/")))


def import_routes(filename, include_tag=None):
    if include_tag is not None and not include_tag.strip():
        raise ValueError("include-tag must not be empty")
    spec = read_yaml(filename, limit=2**20, openapi=True)
    if (not isinstance(spec, dict) or not re.fullmatch(r"3\.\d+\.\d+[-+\w.]*", str(spec.get("openapi")))
            or not isinstance(spec.get("paths"), dict)):
        raise ValueError("expected a local OpenAPI 3.x document with paths")
    rows = []
    skipped = 0
    for route, item in spec["paths"].items():
        get = item.get("get") if isinstance(item, dict) else None
        if (not isinstance(get, dict) or "$ref" in item or "$ref" in get
                or not literal(route) or item.get("parameters") or get.get("parameters") or "requestBody" in get
                or get.get("security", spec.get("security", [])) != []):
            skipped += 1
            continue
        if include_tag is not None:
            tags = get.get("tags")
            if not isinstance(tags, list) or include_tag not in tags:
                skipped += 1
                continue
        responses = get.get("responses")
        codes = sorted(int(k) for k in responses if re.fullmatch("2[0-9]{2}", k)) if isinstance(responses, dict) else []
        if not 1 <= len(codes) <= 10:
            skipped += 1
            continue
        row = {"route": route, "expect-status": codes[0] if len(codes) == 1 else codes}
        if all(isinstance(responses[str(k)], dict)
               and isinstance(responses[str(k)].get("content"), dict)
               and list(responses[str(k)]["content"]) == ["application/json"] for k in codes):
            row["expect-content-type"] = "application/json"
        rows.append(row)
        if len(rows) > 20:
            raise ValueError("more than 20 eligible routes, trim the local specification")
    if not rows:
        raise ValueError("no eligible public GET routes with concrete 2xx responses")
    print(f"Included {len(rows)} GET routes. Skipped {skipped} paths. Review before running.")
    return rows


def enabled(rows):
    return [row for row in rows or [] if not (isinstance(row, dict) and row.get("disabled") is True)]


def runs_script(entry):
    # An export has empty script blocks too.
    scripts = [event.get("script") or {} for event in enabled(entry.get("event"))]
    return any(script.get("src") or "".join(script.get("exec") or []).strip() for script in scripts)


def split_url(url):
    if isinstance(url, dict) and "path" in url:
        host, route = url.get("host") or "", url["path"]
        host = ".".join(host) if isinstance(host, list) else host
        route = "/".join(route) if isinstance(route, list) else route.removeprefix("/")
    else:
        raw = url["raw"] if isinstance(url, dict) else url
        host, _, route = re.sub(r"^\w+://", "", re.split("[?#]", raw)[0]).partition("/")
    return host, "/" + route


def skip_reason(request, auth, scripted):
    if request.get("method", "GET") != "GET":
        return "method"
    url = request["url"]
    host, route = split_url(url)
    if auth is not None and auth.get("type") != "noauth" or "@" in host:
        return "authentication"
    if any(row["key"].strip().lower() not in _PLAIN_HEADERS or "{{" in row["value"]
           for row in enabled(request.get("header"))):
        return "header"
    if scripted:
        return "script"
    body = request.get("body") or {}
    if body and body.get("disabled") is not True and ("mode" not in body or body.get(body["mode"])):
        return "body"
    query = url.get("query") if isinstance(url, dict) else None
    if enabled(query) if isinstance(query, list) else "?" in (url if isinstance(url, str) else url.get("raw") or ""):
        return "query data"
    # The host is ignored, but `{{baseUrl}}{{path}}` and `{{baseUrl}}products` hide where the path begins.
    if not host or re.search(r"}}[^.:]", host) or not literal(route):
        return "variable or unsupported path"
    return None


def import_collection(filename):
    routes, skipped = {}, Counter()
    try:
        with open(filename, "rb") as source:
            raw = source.read(2**20 + 1)
        if len(raw) > 2**20:
            raise ValueError("file too large")
        collection = decode(raw)
        if not _COLLECTION.fullmatch(collection["info"]["schema"]):
            raise ValueError("another format")
        waiting = [(collection, None, False)]
        while waiting:
            entry, auth, scripted = waiting.pop()
            if ("item" in entry) == ("request" in entry):
                raise ValueError("neither a folder nor a request")
            scripted = scripted or runs_script(entry)
            settings = entry if "item" in entry else entry["request"]
            if isinstance(settings, str):
                settings = {"url": settings}
            if settings.get("auth") is not None:
                auth = settings["auth"]
            if "item" in entry:
                waiting += [(child, auth, scripted) for child in entry["item"][::-1]]
                continue
            try:
                reason = skip_reason(settings, auth, scripted)
            except (AttributeError, KeyError, TypeError):
                reason = "incomplete request"
            if reason:
                skipped[reason] += 1
            else:
                routes[split_url(settings["url"])[1]] = None
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise ValueError("expected a local Postman Collection v2.1 JSON file (1 MiB maximum)") from None
    reasons = ", ".join(f"{reason}: {count}" for reason, count in skipped.most_common())
    summary = f"Skipped {sum(skipped.values())} requests" + (f" ({reasons})." if reasons else ".")
    if not routes:
        raise ValueError(f"no eligible public GET requests. {summary}")
    if len(routes) > 20:
        raise ValueError(f"more than 20 eligible routes, trim the local collection. {summary}")
    print(f"Included {len(routes)} GET routes. {summary} Review before running.")
    return [{"route": route, "expect-status": 200} for route in routes]


def generate(argv):
    parser = argparse.ArgumentParser(prog="http-release-gate init", allow_abbrev=False,
                                     description="Create a local YAML policy without making requests.")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--ready", help="optional separate health route")
    parser.add_argument("--route", help="GET route, defaults to /products")
    parser.add_argument("--require-key")
    parser.add_argument("--max-p95-ms", type=int)
    parser.add_argument("--from-openapi", metavar="FILE")
    parser.add_argument("--from-postman", metavar="FILE", help="import GET requests of a Collection v2.1 file")
    parser.add_argument("--include-tag", metavar="TAG", help="import GET operations with this exact tag")
    parser.add_argument("--output", default="gate.yml")
    parser.add_argument("--github-actions", action="store_true", help="also create a workflow for gate.yml")
    args = parser.parse_args(argv)
    if not argv and sys.stdin.isatty():
        try:
            args.port = int(input("Application port [8001] ").strip() or "8001")
            args.ready = input("Health route [skip] ").strip() or None
            args.route = input("API route [/products] ").strip() or "/products"
            args.require_key = input("Required JSON key [skip] ").strip() or None
            limit = input("Maximum p95 in ms [skip] ").strip()
            args.max_p95_ms = int(limit) if limit else None
            args.github_actions = input("Generate GitHub Actions workflow? [y/N] ").strip().lower() in ("y", "yes")
        except (ValueError, EOFError):
            parser.error("expected a complete setup with integer port and latency")
    if args.github_actions and args.output != "gate.yml":
        parser.error("--github-actions uses gate.yml in the current directory")
    if args.include_tag is not None and args.from_openapi is None:
        parser.error("--include-tag requires --from-openapi")
    explicit = any(x is not None for x in (args.route, args.ready, args.require_key))
    if sum((args.from_openapi is not None, args.from_postman is not None, explicit)) > 1:
        parser.error("choose --from-openapi, --from-postman or explicit route settings")
    try:
        import yaml
    except ImportError:
        parser.error("install PyYAML to create policies")
    try:
        if args.from_openapi is not None:
            rows = import_routes(args.from_openapi, include_tag=args.include_tag)
        elif args.from_postman is not None:
            rows = import_collection(args.from_postman)
        else:
            rows = [{"route": args.route if args.route is not None else "/products", "expect-status": 200}]
            if args.require_key is not None:
                rows[0]["require-key"] = args.require_key
        for row in rows:
            row.update({"samples": 5, "min-pct": 100})
            if args.max_p95_ms is not None:
                row["max-p95-ms"] = args.max_p95_ms
        if args.ready is not None:
            rows.insert(0, {"name": "health", "route": args.ready, "samples": 1, "min-pct": 100})
        config = {"port": args.port, "endpoints": rows}
        parse_policy(config)
        data = yaml.safe_dump(config, sort_keys=False, allow_unicode=False)
        if len(data.encode()) > 65536:
            raise ValueError("generated policy exceeds 64 KiB")
        files = {Path(args.output): data}
        if args.github_actions:
            files[Path(".github/workflows/http-release-gate.yml")] = _WORKFLOW
        if any(path.exists() or path.is_symlink() for path in files):
            raise ValueError("output exists, choose a new location")
        created = []
        try:
            for path, content in files.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("x", encoding="utf-8", newline="\n") as stream:
                    created.append(path)
                    stream.write(content)
            load_policy(args.output)
        except (OSError, ValueError):
            for path in created:
                path.unlink(missing_ok=True)
            raise
    except ValueError as exc:
        parser.error(str(exc))
    except OSError:
        parser.error("cannot create setup files, check the destination")
    print(f"Created {args.output}. Checks configured: {len(rows)}. Review the routes before sending traffic.")
    if args.github_actions:
        print("Created .github/workflows/http-release-gate.yml. Add .github/scripts/start-api.sh for live checks.")
    return 0


def validate(argv):
    parser = argparse.ArgumentParser(prog="http-release-gate", allow_abbrev=False)
    parser.add_argument("--validate-config", metavar="YAML", required=True)
    args = parser.parse_args(argv)
    try:
        _, endpoints = load_policy(args.validate_config)
    except ValueError as exc:
        parser.error(str(exc))
    print(f"Valid policy. Endpoints: {len(endpoints)}. No requests sent.")
    return 0
