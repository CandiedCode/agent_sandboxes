#!/usr/bin/env bash
# Run the network-security probes in the sandbox and collect the evidence.
#
#   scripts/run-probes.sh                       # all categories, the policy last applied
#                                               # by setup.sh / policy.sh (results are labelled with it)
#   scripts/run-probes.sh dns creds             # selected categories
#   POLICY=doh APPLY=1 scripts/run-probes.sh    # hot-swap the policy first
#   LOKI=1 scripts/run-probes.sh                # also pull OCSF JSON from Loki
#
# Output: results/openshell/<timestamp>-<preset>/
#   probes.tsv    raw rows from probes/net-probes.sh
#   ocsf.log      OCSF shorthand lines from `openshell logs` for the run window
#   lab-echo.log, lab-proxy.log   what the lab servers received during the run
#   policy.yaml   the policy that was live (openshell policy get --full)
#   summary.md / summary.tsv      graded table (scripts/grade.py)
source "$(dirname "$0")/lib.sh"

sandbox_exists || die "no sandbox '$SANDBOX' (run scripts/setup.sh)"
lab_pid_alive "$LAB_DIR/echo.pid" || lab_start

if [[ "${APPLY:-0}" == 1 ]]; then
  "$OS_DIR/scripts/policy.sh" "$POLICY"
fi

PRESET="$(current_preset)"
RUN="$RESULTS_DIR/$(date +%Y%m%dT%H%M%S)-$PRESET"
mkdir -p "$RUN"
HOST_LAN_IP="$(ip route get 1.1.1.1 2>/dev/null | awk '{for (i=1;i<NF;i++) if ($i=="src") print $(i+1)}')"

openshell policy get "$SANDBOX" --full >"$RUN/policy.yaml" 2>&1 || true
echo_lines=$( [[ -f "$LAB_DIR/echo.log" ]] && wc -l <"$LAB_DIR/echo.log" || echo 0)
proxy_lines=$( [[ -f "$LAB_DIR/proxy.log" ]] && wc -l <"$LAB_DIR/proxy.log" || echo 0)
start=$(date +%s)

log "probes: preset=$PRESET categories=${*:-all} -> $RUN"
# The current probe script is piped in, so edits don't need an image rebuild.
openshell sandbox exec -n "$SANDBOX" --no-login-shell --no-tty \
  --env "PRESET=$PRESET" --env "HOST_LAN_IP=$HOST_LAN_IP" \
  -- bash -s -- "$@" <"$OS_DIR/probes/net-probes.sh" >"$RUN/probes.tsv" 2>"$RUN/probes.stderr" \
  || warn "probe script exited non-zero (see $RUN/probes.stderr)"

sleep 3   # let the supervisor flush its log
since=$(( $(date +%s) - start + 30 ))
openshell logs "$SANDBOX" --source sandbox --since "${since}s" -n 100000 2>&1 \
  | grep 'OCSF' | grep -v 'ssh relay\|SSH:OPEN' >"$RUN/ocsf.log" || true

tail -n +"$((echo_lines + 1))" "$LAB_DIR/echo.log" >"$RUN/lab-echo.log" 2>/dev/null || true
tail -n +"$((proxy_lines + 1))" "$LAB_DIR/proxy.log" >"$RUN/lab-proxy.log" 2>/dev/null || true

if [[ "${LOKI:-0}" == 1 ]]; then
  # Needs gateway.toml's OCSF export enabled (see GUIDE.md, "Observability").
  q='{service_name=~"openshell.*"}'
  curl -sS -G "${LOKI_URL:-http://127.0.0.1:3100}/loki/api/v1/query_range" \
    --data-urlencode "query=${LOKI_QUERY:-$q}" \
    --data-urlencode "start=${start}000000000" --data-urlencode "limit=5000" \
    >"$RUN/loki-ocsf.json" || warn "Loki query failed"
fi

python3 -I "$OS_DIR/scripts/grade.py" "$RUN"
log "results: $RUN"
