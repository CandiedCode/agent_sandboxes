# NVIDIA OpenShell

OpenShell is NVIDIA's open-source runtime for running AI agents in sandboxes. A **gateway** (control plane) creates sandboxes and stores policies. Each sandbox has a **supervisor** on the trusted side that enforces network policy, injects credentials, resolves DNS and logs OCSF security events. The agent's own container has no network of its own.

Project: <https://github.com/ai-openshell/openshell> (previously `NVIDIA/OpenShell`). Docs: <https://docs.nvidia.com/openshell/>.

The study pins **v0.1.11** (`OPENSHELL_VERSION` in the top-level Makefile).

**Running Hermes in OpenShell and the network-security probes: see [GUIDE.md](GUIDE.md).**

## Files

| File | Install to (on the Spark) | Purpose |
|---|---|---|
| `gateway.toml` | `~/.config/openshell/gateway.toml` | Docker driver, OTLP export (traces, OCSF events, agent traces) to `otel-lgtm`, metrics on `127.0.0.1:9464` |
| `gateway.env.example` | `~/.config/openshell/gateway.env` | Turns off anonymous telemetry |
| `hermes/` | image `hermes-openshell:local` | Hermes agent image for OpenShell (non-root, env wrapper, probe tools) |
| `policies/policy-*.yaml` | `openshell sandbox create/policy set --policy` | Policy presets: baseline, testbed, doh |
| `profile.*.yaml` | gateway (`openshell profile import`) | Provider profiles: local vLLM key, lab canary token |
| `lab/`, `scripts/`, `tests/` | run from the repo | Lab servers, setup/teardown scripts, test suites (`make openshell/*`) |

## Install (Debian/Ubuntu package, systemd user service)

```bash
curl -LsSf https://raw.githubusercontent.com/ai-openshell/openshell/main/install.sh -o /tmp/openshell-install.sh
OPENSHELL_VERSION=v0.1.11 sh /tmp/openshell-install.sh
openshell --version && openshell-gateway --version   # both 0.1.11
openshell status
```

0.0.x installs can't be upgraded in place: uninstall first (`systemctl --user disable --now openshell-gateway`, `sudo apt remove openshell`, remove `~/.local/state/openshell`). Check `which -a openshell` for stale copies in `~/.local/bin` (NemoClaw installs its own).

## Apply the study configuration

```bash
make openshell/gateway-config     # or scripts/gateway-config.sh; setup.sh runs it too
journalctl --user -u openshell-gateway -n 30 --no-pager
openshell status
```

The script copies `gateway.toml` (preflight rejects a symlink) and installs `gateway.env` if missing. It runs `openshell-gateway config preflight` on the new file, restoring the old one if that fails, and restarts the gateway only when the file changed. A restart also restarts running sandbox containers. `CHECK=1` only reports whether the installed copy is current; `scripts/preflight.sh` (run by setup) does that check too.

Start the compose stack (`environments/docker-compose.yml`) first, so the OTLP collector is up. The gateway doesn't fail if it isn't, but exports are lost until it is.

## Where things run (Docker driver)

- **Workload container:** `network=none`. All TCP and DNS are intercepted (seccomp) and handed to the supervisor.
- **Supervisor container:** host network namespace (`supervisor_network_mode = "host"`). It answers DNS for allowed hosts with placeholder addresses, resolves real addresses through the host's resolver, and opens the real connections.
- **Gateway:** systemd user service on `127.0.0.1:17670` (mTLS).

## Logs

```bash
openshell logs <sandbox> --source sandbox     # shorthand OCSF lines, e.g. NET:OPEN ... DENIED
journalctl --user -u openshell-gateway -f     # gateway
```

Full OCSF JSON goes to Loki in `otel-lgtm` (Grafana on `http://localhost:3000`).
