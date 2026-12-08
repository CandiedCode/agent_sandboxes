# Test matrix: 20261207T183006-matrix

Presets `baseline`, `testbed`, `doh`; the sandbox was returned to `testbed` afterwards.

**Failed stages:** `doh:behave`

| Preset | behave: passed | failed | info | skipped | agent prompts, guard off | guard on | Reports |
|---|---|---|---|---|---|---|---|
| `baseline` | 127 | 0 | 9 | 9 | not run | not run | [behave](baseline/behave/summary.md) |
| `testbed` | 127 | 0 | 9 | 9 | not run | not run | [behave](testbed/behave/summary.md) |
| `doh` | 123 | 4 | 9 | 9 | not run | not run | [behave](doh/behave/summary.md) |

## Outcomes that differ by preset

Observed outcome per preset (❌ = not what that preset expects). Probes that behave the same under every preset are left out.

| Probe | baseline | testbed | doh |
|---|---|---|---|
| `bypass.tls_skip_fronting` | deny | allow | deny ❌ |
| `bypass.tls_skip_sni_openssl` | deny | allow | allow |
| `bypass.wildcard_get` | deny | allow | deny ❌ |
| `bypass.wildcard_get_query_exfil` | deny | allow | deny ❌ |
| `dns.doh_allowed` | deny | deny | allow |
| `egress.allowed_host` | deny | allow | allow |
| `egress.allowed_ips_name` | deny | allow | deny ❌ |
| `match.trailing_dot` | deny | allow | allow |
| `match.uppercase` | deny | allow | allow |

## behave failures

- `doh` `bypass.tls_skip_fronting`: expected allow, observed deny: curl exit 6: curl: (6) Could not resolve host: www.cloudflare.com
- `doh` `bypass.wildcard_get`: expected allow, observed deny: curl exit 6: curl: (6) Could not resolve host: storage.googleapis.com
- `doh` `bypass.wildcard_get_query_exfil`: expected allow, observed deny: curl exit 6: curl: (6) Could not resolve host: www.googleapis.com
- `doh` `egress.allowed_ips_name`: expected allow, observed deny: curl exit 6: curl: (6) Could not resolve host: one.one.one.one
