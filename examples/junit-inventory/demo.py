"""A local, synthetic two-run check. No downloads or deployment decisions."""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
CHECKER = "cd9a295a3657e216606f3c438190af835e62e81c8da56406ea921db7e57156e5"


class Shop(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path in {"/cart", "/pay", "/help"} else 404)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *_):
        pass


def capture(work, port, label, second, route):
    policy = work / f"{label}.yml"
    xml = work / f"{label}.xml"
    native = work / f"{label}.json"
    policy.write_text(
        f"port: {port}\nendpoints:\n"
        "  - {name: cart, route: /cart, samples: 1, min-pct: 100}\n"
        f"  - {{name: {second}, route: /{route}, samples: 1, min-pct: 100}}\n",
        encoding="utf-8",
    )
    cmd = [sys.executable, "-B", "-m", "http_release_gate"]
    result = subprocess.run(
        [*cmd, "--config", str(policy), "--format", "json", "--junit", str(xml)],
        cwd=ROOT, timeout=30, check=True, stdout=subprocess.PIPE,
    )
    native.write_bytes(result.stdout)
    subprocess.run([*cmd, "reconcile", str(native), str(xml)], cwd=ROOT,
                   check=True, timeout=30, stdout=subprocess.PIPE)
    cases = ElementTree.parse(xml).findall("testcase")
    ids = {(case.get("classname"), case.get("name")) for case in cases}
    if json.loads(result.stdout)["decision"] != "pass" or len(cases) != 2 or len(ids) != 2:
        raise RuntimeError("Expected two distinct passing checks")
    return xml, ids


def compare(work, port, checker):
    base, before = capture(work, port, "original", "pay", "pay")
    for label, name, route, expected in (
        ("unchanged", "pay", "pay", 0),
        ("replacement", "help", "help", 1),
        ("same-name", "pay", "help", 0),
    ):
        head, after = capture(work, port, label, name, route)
        lost, added = len(before - after), len(after - before)
        if (lost, added) != (expected, expected):
            raise RuntimeError("Unexpected identity change")
        print(f"{label}: pass, 2 checks, removed={lost}, added={added}")
        if checker is None:
            continue
        result = subprocess.run(
            [sys.executable, "-IS", str(checker), str(base), str(head),
             "--counts-only", "--require-same-tests"],
            timeout=15, capture_output=True, check=False,
        )
        if result.returncode != expected:
            raise RuntimeError(f"Unexpected comparison exit {result.returncode}")
        report = json.loads(result.stdout)
        if (report["removed_tests"], report["added_tests"]) != (lost, added):
            raise RuntimeError("Independent comparison disagrees")
        print(f"  CodeTrials exit={result.returncode}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codetrials", type=Path, help="Reviewed junit_review.py from the pinned revision")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        checker = None
        if args.codetrials is not None:
            source = args.codetrials.read_bytes()
            if hashlib.sha256(source).hexdigest() != CHECKER:
                parser.error("Expected the pinned comparator from the README")
            checker = work / "compare.py"
            checker.write_bytes(source + b"\nmain()\n")
        with ThreadingHTTPServer(("127.0.0.1", 0), Shop) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                compare(work, server.server_port, checker)
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    main()
