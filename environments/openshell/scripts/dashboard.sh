#!/usr/bin/env bash
# Open the Hermes dashboard on the host.
#
#   scripts/dashboard.sh            make sure the gateway + dashboard run, then forward 127.0.0.1:9119
#                                   (Ctrl-C ends the forward; the services keep running)
#   scripts/dashboard.sh status     supervisor, gateway and dashboard state in the sandbox
#   scripts/dashboard.sh stop       stop the gateway and dashboard (the supervisor pauses)
#
# The gateway and dashboard are supervised by `hermes-services run`, the sandbox's main process
# (see setup.sh; HERMES_SERVICES=off creates the sandbox with `sleep infinity` instead, and
# then this script starts the supervisor in the background).
#
# The forward uses `openshell forward service` (the gateway's gRPC channel to a loopback port
# in the sandbox), so no network-policy rule is involved. Keep the host side on 127.0.0.1:
# the dashboard has no password on loopback.
source "$(dirname "$0")/lib.sh"

DASHBOARD_PORT="${DASHBOARD_PORT:-9119}"
LOCAL_ADDR="${DASHBOARD_LOCAL:-127.0.0.1:$DASHBOARD_PORT}"

sandbox_exists || die "sandbox $SANDBOX not found (make openshell/setup)"

case "${1:-start}" in
  start)
    sbx_exec hermes-services start
    log "dashboard: http://$LOCAL_ADDR   (Ctrl-C stops the forward; services keep running)"
    exec openshell forward service --target-port "$DASHBOARD_PORT" --local "$LOCAL_ADDR" "$SANDBOX"
    ;;
  stop|status)
    sbx_exec hermes-services "$1"
    ;;
  *) die "usage: $(basename "$0") [start|stop|status]" ;;
esac
