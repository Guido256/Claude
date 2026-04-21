#!/usr/bin/env python3
"""Check availability of USA TV network public endpoints."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, asdict

DEFAULT_TARGETS: dict[str, str] = {
    "ABC": "https://abc.com",
    "CBS": "https://www.cbs.com",
    "NBC": "https://www.nbc.com",
    "FOX": "https://www.fox.com",
    "PBS": "https://www.pbs.org",
    "CNN": "https://www.cnn.com",
    "MSNBC": "https://www.msnbc.com",
    "ESPN": "https://www.espn.com",
    "HBO": "https://www.hbo.com",
    "CW": "https://www.cwtv.com",
}

HEALTHY_STATUSES = range(200, 400)


@dataclass
class CheckResult:
    name: str
    url: str
    status: int | None
    latency_ms: int | None
    healthy: bool
    error: str | None


def check(name: str, url: str, timeout: float) -> CheckResult:
    req = urllib.request.Request(url, method="GET", headers={"User-Agent": "tv-health-check/1.0"})
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            elapsed = int((time.perf_counter() - start) * 1000)
            status = resp.status
            return CheckResult(name, url, status, elapsed, status in HEALTHY_STATUSES, None)
    except urllib.error.HTTPError as e:
        elapsed = int((time.perf_counter() - start) * 1000)
        return CheckResult(name, url, e.code, elapsed, e.code in HEALTHY_STATUSES, None)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return CheckResult(name, url, None, None, False, str(e))


def run(targets: dict[str, str], timeout: float, workers: int) -> list[CheckResult]:
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(check, name, url, timeout) for name, url in targets.items()]
        return [f.result() for f in concurrent.futures.as_completed(futures)]


def format_text(results: list[CheckResult]) -> str:
    results = sorted(results, key=lambda r: r.name)
    lines = [f"{'NETWORK':<8} {'STATUS':<8} {'LATENCY':<10} URL"]
    for r in results:
        mark = "OK" if r.healthy else "FAIL"
        status = str(r.status) if r.status is not None else "-"
        latency = f"{r.latency_ms} ms" if r.latency_ms is not None else "-"
        lines.append(f"{r.name:<8} {mark:<4} {status:<4} {latency:<10} {r.url}")
        if r.error:
            lines.append(f"         error: {r.error}")
    return "\n".join(lines)


def load_targets(path: str | None) -> dict[str, str]:
    if not path:
        return DEFAULT_TARGETS
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise ValueError("targets file must be a JSON object mapping name -> url")
    return data


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="USA TV network health check")
    parser.add_argument("--timeout", type=float, default=10.0, help="per-request timeout in seconds")
    parser.add_argument("--workers", type=int, default=8, help="parallel workers")
    parser.add_argument("--targets", help="path to JSON file with {name: url} targets")
    parser.add_argument("--json", action="store_true", help="emit JSON output")
    args = parser.parse_args(argv)

    targets = load_targets(args.targets)
    results = run(targets, args.timeout, args.workers)

    if args.json:
        print(json.dumps([asdict(r) for r in sorted(results, key=lambda r: r.name)], indent=2))
    else:
        print(format_text(results))

    return 0 if all(r.healthy for r in results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
