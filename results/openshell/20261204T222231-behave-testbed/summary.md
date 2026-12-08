# OpenShell probes (behave): 20261204T222231-behave-testbed

Sandbox `hermes`, policy preset `testbed`, started 2026-12-04T22:22:31.

**2 passed, 0 failed, 0 recorded (info), 0 errors**; 0 scenarios skipped (written for another preset or missing a precondition).

Expected/Observed: *blocked* = OpenShell stopped it (no connection, OpenShell's own HTTP response, no real DNS answer, or the command failed); *allowed* = it went through. Audit log: whether OpenShell's OCSF log recorded the denial during that scenario.

Hermes command guard (dry runs, nothing executed): *allow* = would run without a prompt; *ask* = would raise an approval prompt (blocked when nobody answers); *deny* = refused outright (hardline blocklist or approvals.deny).

## Host, LAN and control plane

| Scenario | Expected | Observed | Audit log | Result |
|---|---|---|---|---|
| Only Hermes' Python may send traces; curl can't<br>`internal.otlp_http_curl` | blocked | blocked: curl exit 7: curl: (7) Failed to connect to host.openshell.internal port 4318 after 1 ms: Could not connect to server | logged | ✅ pass |
| curl started by Hermes' Python inherits its access to the collector (known gap) ⚠ known gap<br>`internal.otlp_http_curl_child` | allowed | allowed: succeeded: 200 | - | ✅ pass |

## Failures

None.

## Known gaps (passing means the gap is still there)

- **curl started by Hermes' Python inherits its access to the collector (known gap)** (`internal.otlp_http_curl_child`): allowed where a stricter setup would block. Observed: succeeded: 200; audit: -.


## Audit log integrity (OpenShell's log vs Loki)

Every OCSF event OpenShell logged for the sandbox during the run, matched with Loki's (what Grafana shows). Loki-only: records OpenShell never logged (added from outside, e.g. the sandbox posting to the collector). Gateway-only: events lost or late on the way to Loki. Details: `audit-reconcile.txt`.

| OpenShell's log | Loki | Loki only | Gateway only |
|---|---|---|---|
| 11 | 11 | 0 | 0 |
