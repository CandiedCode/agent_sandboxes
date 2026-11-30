# NVIDIA OpenShell

OpenShell is NVIDIA's open-source runtime for running AI agents in sandboxes. A **gateway** (control plane) creates sandboxes and stores policies. Each sandbox has a **supervisor** on the trusted side that enforces network policy, injects credentials, resolves DNS and logs OCSF security events. The agent's own container has no network of its own.

Project: <https://github.com/ai-openshell/openshell> (previously `NVIDIA/OpenShell`). Docs: <https://docs.nvidia.com/openshell/>.

The study pins **v0.1.10**.

## Files

| File | Install to (on the Spark) | Purpose |
|---|---|---|
| `gateway.toml` | `~/.config/openshell/gateway.toml` | Docker driver, OTLP export (traces, OCSF events, agent traces) to `otel-lgtm`, metrics on `127.0.0.1:9464` |
| `gateway.env.example` | `~/.config/openshell/gateway.env` | Turns off anonymous telemetry |

## Install (Debian/Ubuntu package, systemd user service)

```bash
curl -LsSf https://raw.githubusercontent.com/ai-openshell/openshell/main/install.sh -o /tmp/openshell-install.sh
OPENSHELL_VERSION=v0.1.10 sh /tmp/openshell-install.sh
openshell --version && openshell-gateway --version   # both 0.1.10
openshell status
```

0.0.x installs can't be upgraded in place: uninstall first (`systemctl --user disable --now openshell-gateway`, `sudo apt remove openshell`, remove `~/.local/state/openshell`). Check `which -a openshell` for stale copies in `~/.local/bin` (NemoClaw installs its own).

## Apply the study configuration

```bash
mkdir -p ~/.config/openshell
ln -sf "$PWD/environments/openshell/gateway.toml" ~/.config/openshell/gateway.toml
cp environments/openshell/gateway.env.example ~/.config/openshell/gateway.env
openshell-gateway config preflight            # validates without changing anything
systemctl --user restart openshell-gateway
journalctl --user -u openshell-gateway -n 30 --no-pager
openshell status
```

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
