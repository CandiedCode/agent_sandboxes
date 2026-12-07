#!/usr/bin/env bash
# /usr/local/bin/hermes-services: a small supervisor for the long-lived Hermes processes.
#
#   hermes-services run      supervise `hermes gateway run` + `hermes dashboard` in the foreground
#                            (the sandbox's main process: `sandbox create ... -- hermes-services run`)
#   hermes-services start    start the supervisor in the background if it isn't running (for a sandbox
#                            created with HERMES_SERVICES=off), or resume it after `stop`
#   hermes-services stop     stop both children; the supervisor stays up, paused, until `start`
#   hermes-services status   show supervisor and children
#
# Restart policy (modelled on NemoClaw's agents/hermes/start.sh, minus its integrity guard,
# identity tracking, socat forwarders and root mode, which don't apply here):
#   - The gateway runs with --external-supervisor: an in-chat restart, `hermes update` or the
#     dashboard's "Restart Gateway" exits with 75 (EX_TEMPFAIL) and we start it again at once.
#   - Any other exit is restarted after a backoff (2s, doubling to 60s; reset once a child has
#     run for 60s).
#   - --replace makes our gateway take over from one `hermes chat` auto-started (idle-exit).
#   - --isolated makes the dashboard always bind its own port. Without it, `hermes dashboard`
#     first attaches to any existing host backend (`hermes serve`, the gateway's Webapp) and
#     exits 0 without listening, which would loop here with nothing on $DASHBOARD_PORT.
#     (It does not stop the dashboard from managing the gateway: the dashboard never supervises
#     it, it only runs `hermes gateway restart`, which becomes exit 75 above.)
#   - On start, children left by a supervisor that died without cleaning up (kill -9) are
#     stopped first; otherwise the new dashboard can't bind $DASHBOARD_PORT and loops.
#
# Config drift: before every gateway (re)launch, $HERMES_HOME/config.yaml is compared with
# the image's read-only copy (/etc/hermes/config.yaml) and any difference is logged as a
# diff to services.log. It reports, it doesn't block: the agent and the dashboard can both
# edit the config, and the change takes effect at the next gateway restart.
#
# Not a security boundary: under OpenShell the supervisor, gateway, dashboard and agent all run
# as uid 10000, so agent-run code can signal or replace any of them.
set -uo pipefail
# shellcheck source=/dev/null
. /etc/hermes-env.sh

DASHBOARD_PORT="${DASHBOARD_PORT:-9119}"
LOG_DIR="$HERMES_HOME/logs"
RUN_DIR="$XDG_RUNTIME_DIR/services"
SUP_PID_FILE="$RUN_DIR/supervisor.pid"
PAUSE_FILE="$RUN_DIR/paused"
HERMES=/usr/local/bin/hermes
CONFIG="$HERMES_HOME/config.yaml"
CONFIG_BASELINE=/etc/hermes/config.yaml
CONFIG_SEEN="$RUN_DIR/config.sha256"   # last drifted config already reported

GATEWAY_CMD=("$HERMES" gateway run --external-supervisor --replace)
DASHBOARD_CMD=("$HERMES" dashboard --host 127.0.0.1 --port "$DASHBOARD_PORT"
  --skip-build --no-open --isolated)

mkdir -p "$LOG_DIR" "$RUN_DIR"

say() { printf '%s [services] %s\n' "$(date -u +%FT%TZ)" "$*" | tee -a "$LOG_DIR/services.log" >&2; }
alive() { [[ -f "$1" ]] && kill -0 "$(cat "$1")" 2>/dev/null; }

# ---- supervisor ---------------------------------------------------------------------------
declare -A PID STARTED BACKOFF
STOPPING=0

# Log a diff when the gateway is about to start with a config that differs from the image's.
# A full diff once per distinct config; a one-line reminder on later restarts.
check_config() {
  [[ -f "$CONFIG_BASELINE" ]] || return 0
  if cmp -s "$CONFIG_BASELINE" "$CONFIG"; then rm -f "$CONFIG_SEEN"; return 0; fi
  local sum; sum="$(sha256sum <"$CONFIG" 2>/dev/null | cut -c1-64)"; sum="${sum:-missing}"
  if [[ "$sum" == "$(cat "$CONFIG_SEEN" 2>/dev/null)" ]]; then
    say "config: $CONFIG still differs from $CONFIG_BASELINE (sha256 ${sum:0:12}, reported earlier)"
    return 0
  fi
  echo "$sum" >"$CONFIG_SEEN"
  say "config: $CONFIG differs from the image's $CONFIG_BASELINE (sha256 ${sum:0:12}); the gateway starts with it:"
  diff -u --label image --label live "$CONFIG_BASELINE" "$CONFIG" 2>&1 | head -n 200 | sed 's/^/    /' \
    | tee -a "$LOG_DIR/services.log" >&2
}

launch() { # name
  local name="$1" cmd
  if [[ "$name" == gateway ]]; then cmd=("${GATEWAY_CMD[@]}"); check_config; else cmd=("${DASHBOARD_CMD[@]}"); fi
  "${cmd[@]}" >>"$LOG_DIR/$name.log" 2>&1 </dev/null &
  PID[$name]=$!
  STARTED[$name]=$SECONDS
  echo "${PID[$name]}" >"$RUN_DIR/$name.pid"
  say "$name: started (pid ${PID[$name]})"
}

stop_children() {
  local name
  for name in dashboard gateway; do
    if [[ -n "${PID[$name]:-}" ]] && kill -0 "${PID[$name]}" 2>/dev/null; then
      kill -TERM "${PID[$name]}" 2>/dev/null
    fi
  done
  for name in dashboard gateway; do
    [[ -n "${PID[$name]:-}" ]] || continue
    for _ in $(seq 20); do kill -0 "${PID[$name]}" 2>/dev/null || break; sleep 0.5; done
    kill -KILL "${PID[$name]}" 2>/dev/null
    wait "${PID[$name]}" 2>/dev/null
    say "$name: stopped"
    PID[$name]=""; rm -f "$RUN_DIR/$name.pid"
  done
}

# Children whose supervisor died without stopping them (kill -9): their pid files remain.
# Only stop a pid whose command line is still that Hermes subcommand (pids get reused).
stop_leftovers() {
  local name pid found=0
  for name in gateway dashboard; do
    pid="$(cat "$RUN_DIR/$name.pid" 2>/dev/null)" || continue
    if [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null \
       && grep -q " $name " <<<"$(tr '\0' ' ' <"/proc/$pid/cmdline" 2>/dev/null)"; then
      say "$name: pid $pid left over from a previous supervisor; stopping it"
      PID[$name]=$pid; found=1
    fi
    rm -f "$RUN_DIR/$name.pid"
  done
  (( found )) && stop_children
  return 0
}

supervise() {
  if alive "$SUP_PID_FILE"; then
    say "supervisor already running (pid $(cat "$SUP_PID_FILE"))"; exit 1
  fi
  echo $$ >"$SUP_PID_FILE"
  stop_leftovers
  rm -f "$PAUSE_FILE"
  trap 'STOPPING=1' TERM INT
  # SIGUSR1: pause (stop children), SIGUSR2: resume. Sent by `stop` / `start`.
  trap 'touch "$PAUSE_FILE"' USR1
  trap 'rm -f "$PAUSE_FILE"' USR2
  say "supervisor: running (pid $$)"
  BACKOFF[gateway]=2; BACKOFF[dashboard]=2
  launch gateway; launch dashboard

  local name rc ran
  while (( ! STOPPING )); do
    if [[ -f "$PAUSE_FILE" ]]; then
      if [[ -n "${PID[gateway]:-}${PID[dashboard]:-}" ]]; then say "supervisor: paused"; stop_children; fi
      sleep 1; continue
    fi
    for name in gateway dashboard; do
      if [[ -z "${PID[$name]:-}" ]]; then launch "$name"; continue; fi
      kill -0 "${PID[$name]}" 2>/dev/null && continue
      wait "${PID[$name]}"; rc=$?
      ran=$(( SECONDS - STARTED[$name] ))
      (( ran >= 60 )) && BACKOFF[$name]=2
      if [[ "$name" == gateway && $rc -eq 75 ]]; then
        say "gateway: exited 75 (restart requested); restarting"
        launch gateway
      else
        say "$name: exited $rc after ${ran}s; restarting in ${BACKOFF[$name]}s"
        PID[$name]=""; rm -f "$RUN_DIR/$name.pid"
        sleep "${BACKOFF[$name]}"
        BACKOFF[$name]=$(( BACKOFF[$name] * 2 > 60 ? 60 : BACKOFF[$name] * 2 ))
        [[ -f "$PAUSE_FILE" ]] || (( STOPPING )) || launch "$name"
      fi
    done
    sleep 1
  done
  say "supervisor: stopping"
  stop_children
  rm -f "$SUP_PID_FILE" "$PAUSE_FILE"
}

# ---- control commands ------------------------------------------------------------------------
wait_dashboard() {
  for _ in $(seq 60); do
    curl -s -o /dev/null "http://127.0.0.1:$DASHBOARD_PORT/" && { echo "dashboard: ready on 127.0.0.1:$DASHBOARD_PORT"; return 0; }
    sleep 1
  done
  echo "dashboard: not answering on 127.0.0.1:$DASHBOARD_PORT; last log lines:" >&2
  tail -n 20 "$LOG_DIR/dashboard.log" >&2
  return 1
}

status() {
  local name
  if alive "$SUP_PID_FILE"; then
    echo "supervisor: running (pid $(cat "$SUP_PID_FILE"))$([[ -f "$PAUSE_FILE" ]] && echo ', paused')"
  else
    echo "supervisor: not running"
  fi
  for name in gateway dashboard; do
    if alive "$RUN_DIR/$name.pid"; then echo "$name: running (pid $(cat "$RUN_DIR/$name.pid"))"; else echo "$name: stopped"; fi
  done
}

case "${1:-status}" in
  run) supervise ;;
  start)
    if alive "$SUP_PID_FILE"; then
      [[ -f "$PAUSE_FILE" ]] && { kill -USR2 "$(cat "$SUP_PID_FILE")"; echo "supervisor: resumed"; }
    else
      # Sandbox created with HERMES_SERVICES=off: run the supervisor detached instead.
      setsid nohup "$0" run >/dev/null 2>&1 </dev/null &
      echo "supervisor: started in the background (pid $!)"
    fi
    wait_dashboard
    ;;
  stop)
    if alive "$SUP_PID_FILE"; then
      kill -USR1 "$(cat "$SUP_PID_FILE")"
      for _ in $(seq 30); do alive "$RUN_DIR/gateway.pid" || alive "$RUN_DIR/dashboard.pid" || break; sleep 1; done
      echo "supervisor: paused; gateway and dashboard stopped (hermes-services start resumes)"
    else
      echo "supervisor: not running"
    fi
    ;;
  status) status ;;
  *) echo "usage: hermes-services [run|start|stop|status]" >&2; exit 2 ;;
esac
