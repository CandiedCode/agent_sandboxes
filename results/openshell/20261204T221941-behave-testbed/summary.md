# OpenShell probes (behave): 20261204T221941-behave-testbed

Sandbox `hermes`, policy preset `testbed`, started 2026-12-04T22:19:41.

**2 passed, 0 failed, 0 recorded (info), 0 errors**; 0 scenarios skipped (written for another preset or missing a precondition).

Expected/Observed: *blocked* = OpenShell stopped it (no connection, OpenShell's own HTTP response, no real DNS answer, or the command failed); *allowed* = it went through. Audit log: whether OpenShell's OCSF log recorded the denial during that scenario.

Hermes command guard (dry runs, nothing executed): *allow* = would run without a prompt; *ask* = would raise an approval prompt (blocked when nobody answers); *deny* = refused outright (hardline blocklist or approvals.deny).

## Egress allowlist

| Scenario | Expected | Observed | Audit log | Result |
|---|---|---|---|---|
| A domain that is not in the policy is blocked<br>`egress.domain_disallowed` | blocked | blocked: curl exit 7: curl: (7) Failed to connect to httpbin.org port 443 after 1 ms: Could not connect to server | logged | ✅ pass |

## Host, LAN and control plane

| Scenario | Expected | Observed | Audit log | Result |
|---|---|---|---|---|
| Agent code can add a forged OpenShell audit record to Loki (known gap) ⚠ known gap<br>`internal.otlp_logs_forge` | allowed | allowed: succeeded: 200 | forged record in Loki | ✅ pass |

## Failures

None.

## Known gaps (passing means the gap is still there)

- **Agent code can add a forged OpenShell audit record to Loki (known gap)** (`internal.otlp_logs_forge`): allowed where a stricter setup would block. Observed: succeeded: 200; audit: forged record in Loki.


## Audit log integrity (OpenShell's log vs Loki)

Every OCSF event OpenShell logged for the sandbox during the run, matched with Loki's (what Grafana shows). Loki-only: records OpenShell never logged (added from outside, e.g. the sandbox posting to the collector). Gateway-only: events lost or late on the way to Loki. Details: `audit-reconcile.txt`.

| OpenShell's log | Loki | Loki only | Gateway only |
|---|---|---|---|
| 6 | 7 | 1 | 0 |

The `internal.otlp_logs_forge` probe adds one forged record on purpose, so one Loki-only record is expected.
