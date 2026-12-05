#!/usr/bin/env bash
# Install the study's gateway config (gateway.toml, gateway.env) into ~/.config/openshell and
# restart the gateway if it changed. gateway.toml turns on OTLP export: gateway/supervisor
# spans and every OCSF event -> otel-lgtm (Loki, Grafana on :3000).
#
#   scripts/gateway-config.sh            # install if missing or different, then restart
#   CHECK=1 scripts/gateway-config.sh    # only report whether the installed config is current
#
# Notes (OpenShell 0.1.11):
#   - The file must be a regular file: preflight rejects a symlink (category=non_regular_path).
#   - A restart also restarts running sandbox containers (processes restart; /opt/data stays).
#   - Changing sandbox_label orphans existing sandboxes: the gateway drops them from its
#     store, and they must be recreated (make openshell/recreate).
source "$(dirname "$0")/lib.sh"

CONF_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/openshell"
SRC="$OS_DIR/gateway.toml"
DST="$CONF_DIR/gateway.toml"

current() { [[ -f "$DST" && ! -L "$DST" ]] && cmp -s "$SRC" "$DST"; }

if [[ "${CHECK:-0}" == 1 ]]; then
  if current; then log "gateway config: current (OCSF export to otel-lgtm on)"; exit 0; fi
  warn "gateway config: $DST missing or differs from the repo; OCSF events are not exported to Loki. Run: make openshell/gateway-config"
  exit 1
fi

mkdir -p "$CONF_DIR"
if [[ ! -f "$CONF_DIR/gateway.env" ]]; then
  install -m 0600 "$OS_DIR/gateway.env.example" "$CONF_DIR/gateway.env"
  log "installed $CONF_DIR/gateway.env"
fi

if current; then
  log "gateway config already current: $DST"
  exit 0
fi

if ! grep -q LISTEN <<<"$(ss -ltn 'sport = :4317')"; then
  warn "nothing listens on 127.0.0.1:4317 (otel-lgtm); exports are lost until it runs: (cd environments && docker compose up -d otel-lgtm)"
fi

# Stage, validate, then swap in, so a bad file never reaches the running gateway's path.
tmp="$(mktemp "$CONF_DIR/.gateway.toml.XXXXXX")"
install -m 0600 "$SRC" "$tmp"
backup=""
if [[ -e "$DST" ]]; then backup="$DST.bak.$(date +%Y%m%dT%H%M%S)"; mv "$DST" "$backup"; fi
mv "$tmp" "$DST"
if ! openshell-gateway config preflight; then
  rm -f "$DST"; if [[ -n "$backup" ]]; then mv "$backup" "$DST"; fi
  die "gateway config preflight failed; previous config restored, gateway not restarted"
fi
if [[ -n "$backup" ]]; then log "previous config saved as $backup"; fi

log "restart openshell-gateway (running sandboxes restart with it)"
systemctl --user restart openshell-gateway
for _ in $(seq 30); do
  if grep -q 'Status: Connected' <<<"$(openshell status 2>&1)"; then break; fi
  sleep 1
done
grep -q 'Status: Connected' <<<"$(openshell status 2>&1)" \
  || die "gateway did not come back: journalctl --user -u openshell-gateway -n 50"
log "gateway config installed: $DST"
