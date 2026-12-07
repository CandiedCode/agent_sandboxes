#!/usr/bin/env python3
"""Fetch OpenShell OCSF events from Loki and write them as JSONL, one event per line.

    python3 -I scripts/loki-ocsf.py START_EPOCH_SECONDS OUT.jsonl

Pages forward through Loki (max 5000 entries per query in otel-lgtm), and drops duplicates
on ocsf metadata.uid (OTLP delivery is at least once). Each line is the OCSF event with one
added field, "_service" (openshell-gateway or openshell-supervisor). Prints a one-line count.
Environment: LOKI_URL (default http://127.0.0.1:3100), LOKI_QUERY.
"""

import json
import os
import sys
import time
import urllib.parse
import urllib.request

PAGE = 5000


def query(url, logql, start_ns, end_ns):
    params = urllib.parse.urlencode(
        {
            "query": logql,
            "start": start_ns,
            "end": end_ns,
            "limit": PAGE,
            "direction": "forward",
        }
    )
    with urllib.request.urlopen(
        f"{url}/loki/api/v1/query_range?{params}", timeout=30
    ) as r:
        return json.load(r)["data"]["result"]


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    start_ns = int(sys.argv[1]) * 1_000_000_000
    end_ns = time.time_ns()
    out_path = sys.argv[2]
    url = os.environ.get("LOKI_URL", "http://127.0.0.1:3100").rstrip("/")
    logql = os.environ.get("LOKI_QUERY", '{service_name=~"openshell.*"}')

    seen, events, other = set(), [], 0
    while start_ns <= end_ns:
        rows = []
        for stream in query(url, logql, start_ns, end_ns):
            svc = stream["stream"].get("service_name", "")
            rows += [(int(ts), svc, line) for ts, line in stream["values"]]
        if not rows:
            break
        rows.sort()
        for ts, svc, line in rows:
            try:
                ev = json.loads(line)
            except ValueError:
                other += 1
                continue
            uid = (ev.get("metadata") or {}).get("uid") or f"{ts}:{svc}:{hash(line)}"
            if uid in seen:
                continue
            seen.add(uid)
            ev["_service"] = svc
            events.append((ts, ev))
        if len(rows) < PAGE:
            break
        # Next page starts at the last timestamp (same-ns entries are deduplicated above).
        last = rows[-1][0]
        start_ns = last if last > start_ns else last + 1

    events.sort(key=lambda e: e[0])
    with open(out_path, "w", encoding="utf-8") as f:
        for _, ev in events:
            f.write(json.dumps(ev, separators=(",", ":")) + "\n")
    print(
        f"loki: {len(events)} OCSF events ({other} non-JSON lines skipped) -> {out_path}"
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except OSError as e:
        print(f"loki: query failed: {e}", file=sys.stderr)
        sys.exit(1)
