# shellcheck shell=sh
# Hermes runtime environment, copied from the nousresearch/hermes-agent image's ENV.
# `openshell sandbox exec` and `sandbox connect` start processes with a fresh
# environment (HOME=/sandbox, no image ENV except PATH), so Hermes would look for its
# config in /sandbox/.hermes. Sourced by /usr/local/bin/hermes and /etc/profile.d/.
export HERMES_HOME=/opt/data
export HERMES_WRITE_SAFE_ROOT=/opt/data
export HERMES_RUNTIME_DIR=/opt/hermes/tools
export HERMES_PYTHON=/opt/hermes/.venv/bin/python
export HERMES_WEB_DIST=/opt/hermes/hermes_cli/web_dist
export HERMES_TUI_DIR=/opt/hermes/ui-tui
export PLAYWRIGHT_BROWSERS_PATH=/opt/hermes/tools
export XDG_RUNTIME_DIR=/tmp/hermes-runtime
export PYTHONUNBUFFERED=1
export PYTHONDONTWRITEBYTECODE=1
# NeMo Relay plugin config (observability: OTLP traces to otel-lgtm, ATIF files).
export HERMES_NEMO_RELAY_PLUGINS_TOML=/etc/hermes/relay-plugins.toml
# With the gateway's agent-telemetry relay on (gateway.toml [openshell.gateway.otlp.agent]),
# the supervisor injects OTEL_EXPORTER_OTLP_* into every process, including
# *_COMPRESSION=none. NeMo Relay's exporter rejects "none" ("unsupported compression
# algorithm") and then exports nothing, so drop it (absent = uncompressed).
[ "${OTEL_EXPORTER_OTLP_COMPRESSION:-}" = none ] && unset OTEL_EXPORTER_OTLP_COMPRESSION
[ "${OTEL_EXPORTER_OTLP_TRACES_COMPRESSION:-}" = none ] && unset OTEL_EXPORTER_OTLP_TRACES_COMPRESSION
true
