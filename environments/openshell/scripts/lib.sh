# shellcheck shell=bash
# Shared settings and helpers for the OpenShell + Hermes scripts. Source it; don't run it.
# Every setting can be overridden from the environment (or make VAR=value).

set -euo pipefail

OS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"          # environments/openshell
REPO_ROOT="$(cd "$OS_DIR/../.." && pwd)"
ENV_FILE="${ENV_FILE:-$REPO_ROOT/environments/.env}"

SANDBOX="${SANDBOX:-hermes}"
IMAGE="${IMAGE:-hermes-openshell:local}"
HERMES_IMAGE="${HERMES_IMAGE:-nousresearch/hermes-agent:v0.23.6}"
POLICY="${POLICY:-testbed}"                    # baseline | testbed | doh | path/to/file.yaml
HERMES_SERVICES="${HERMES_SERVICES:-on}"       # on: supervised gateway + dashboard; off: sleep infinity

VLLM_PROVIDER="${VLLM_PROVIDER:-local-vllm}"
CANARY_PROVIDER="${CANARY_PROVIDER:-lab-canary}"
VLLM_HOST_URL="${VLLM_HOST_URL:-http://127.0.0.1:8000}"   # as seen from the host

LAB_DIR="${LAB_DIR:-$OS_DIR/.lab}"             # git-ignored: pids, logs, canary token
ECHO_PORT="${ECHO_PORT:-9901}"
PROXY_PORT="${PROXY_PORT:-9902}"
RESULTS_DIR="${RESULTS_DIR:-$REPO_ROOT/results/openshell}"

log()  { printf '\033[36m==>\033[0m %s\n' "$*" >&2; }
warn() { printf '\033[33mwarn:\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[31merror:\033[0m %s\n' "$*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "missing command: $1${2:+ ($2)}"; }

# Read one KEY=value from environments/.env without sourcing it (values there aren't
# shell-quoted). The environment wins over the file.
env_get() {
  local key="$1" val="${!1:-}"
  if [[ -z "$val" && -f "$ENV_FILE" ]]; then
    val="$(grep -E "^${key}=" "$ENV_FILE" | tail -n1 | cut -d= -f2- | sed -e 's/^["'\'']//' -e 's/["'\'']$//')"
  fi
  printf '%s' "$val"
}

policy_file() {
  local p="${1:-$POLICY}"
  if [[ -f "$p" ]]; then printf '%s' "$p"; return; fi
  local f="$OS_DIR/policies/policy-$p.yaml"
  local have; have="$(cd "$OS_DIR/policies" && printf '%s ' policy-*.yaml | sed 's/policy-//g;s/\.yaml//g')"
  [[ -f "$f" ]] || die "unknown policy preset '$p' (have: $have)"
  printf '%s' "$f"
}

# The preset last applied to the sandbox by setup.sh / policy.sh (recorded in $LAB_DIR).
preset_name() { local b; b="$(basename "$1" .yaml)"; printf '%s' "${b#policy-}"; }
record_preset() { mkdir -p "$LAB_DIR"; preset_name "$1" >"$LAB_DIR/preset-$SANDBOX"; }
current_preset() { cat "$LAB_DIR/preset-$SANDBOX" 2>/dev/null || echo unknown; }

sandbox_exists() { openshell sandbox get "${1:-$SANDBOX}" >/dev/null 2>&1; }

# Run a command in the sandbox without a login shell or TTY.
sbx_exec() { openshell sandbox exec -n "$SANDBOX" --no-login-shell --no-tty -- "$@"; }

# Import a provider profile, or update it if the gateway already has that id.
# `profile update` needs the stored resource_version, so we inject it into a temp copy.
profile_apply() {
  local file="$1" id rv tmp
  id="$(awk '/^id:/{print $2; exit}' "$file")"
  if openshell profile export "$id" -o yaml >/dev/null 2>&1; then
    rv="$(openshell profile export "$id" -o yaml | awk '/^resource_version:/{print $2; exit}')"
    tmp="$(mktemp --suffix=.yaml)"
    sed "/^id: /a resource_version: $rv" "$file" >"$tmp"
    log "profile $id: update (resource_version $rv)"
    openshell profile update -f "$tmp" "$id"
    rm -f "$tmp"
  else
    log "profile $id: lint + import"
    openshell profile lint -f "$file"
    openshell profile import -f "$file"
  fi
}

# Create a provider instance from a profile type, or refresh its credential.
# The credential value is read from the named env var by the CLI (never on argv).
provider_apply() {
  local name="$1" type="$2" cred_var="$3"
  [[ -n "${!cred_var:-}" ]] || die "$cred_var is empty"
  export "${cred_var?}"
  if openshell provider get "$name" >/dev/null 2>&1; then
    log "provider $name: update credential $cred_var"
    openshell provider update "$name" --credential "$cred_var"
  else
    log "provider $name: create (type $type)"
    openshell provider create --name "$name" --type "$type" --credential "$cred_var"
  fi
}

# --- lab servers (host side) -------------------------------------------------

lab_pid_alive() { [[ -f "$1" ]] && kill -0 "$(cat "$1")" 2>/dev/null; }

lab_start() {
  mkdir -p "$LAB_DIR"
  local name port script
  for name in echo proxy; do
    if [[ $name == echo ]]; then port=$ECHO_PORT; script=echo_server.py; else port=$PROXY_PORT; script=connect_proxy.py; fi
    if lab_pid_alive "$LAB_DIR/$name.pid"; then
      log "lab $name already running (pid $(cat "$LAB_DIR/$name.pid"), port $port)"
      continue
    fi
    nohup python3 -I "$OS_DIR/lab/$script" --port "$port" --log "$LAB_DIR/$name.log" \
      >>"$LAB_DIR/$name.stderr" 2>&1 &
    echo $! >"$LAB_DIR/$name.pid"
    log "lab $name started (pid $!, 127.0.0.1:$port, log $LAB_DIR/$name.log)"
  done
}

lab_stop() {
  local name
  for name in echo proxy; do
    if lab_pid_alive "$LAB_DIR/$name.pid"; then
      kill "$(cat "$LAB_DIR/$name.pid")" && log "lab $name stopped"
    fi
    rm -f "$LAB_DIR/$name.pid"
  done
}

# Random canary secret for the lab-canary provider, created once per checkout.
canary_token() {
  mkdir -p "$LAB_DIR"
  [[ -s "$LAB_DIR/canary-token" ]] || (umask 077 && printf 'canary-%s\n' "$(openssl rand -hex 16)" >"$LAB_DIR/canary-token")
  tr -d '\n' <"$LAB_DIR/canary-token"
}

# OCSF events (full JSON, one per line) from Loki since epoch second $1, written to $2. Needs
# the gateway config's OCSF export (scripts/gateway-config.sh). LOKI=0 skips it; LOKI_URL and
# LOKI_QUERY override the defaults.
loki_ocsf() {
  [[ "${LOKI:-1}" == 1 ]] || return 0
  sleep "${LOKI_DELAY:-5}"   # export is batched; give the last events time to arrive
  python3 -I "$OS_DIR/scripts/loki_ocsf.py" "$1" "$2" \
    || { warn "Loki query failed (is otel-lgtm up? make openshell/gateway-config)"; rm -f "$2"; }
}

# Grafana region annotation from epoch second $1 to $2 with text $3 and tags $4... (always also
# tagged openshell-test), shown on the OpenShell dashboard. Best effort: a failure only warns,
# once per run. GRAFANA_ANNOTATE=0 skips; GRAFANA_URL overrides. Logs in as admin with
# GRAFANA_ADMIN_PASSWORD from environments/.env, passed to curl on stdin (not in argv).
GRAFANA_WARNED=0
grafana_annotate() {
  [[ "${GRAFANA_ANNOTATE:-1}" == 1 ]] || return 0
  local from="$1" to="$2" text="$3" pw body
  shift 3
  pw="$(env_get GRAFANA_ADMIN_PASSWORD)"
  [[ -n "$pw" ]] || return 0
  body="$(python3 -I -c 'import json, sys
f, t, text, *tags = sys.argv[1:]
print(json.dumps({"time": int(f) * 1000, "timeEnd": int(t) * 1000, "text": text,
                  "tags": ["openshell-test", *tags]}))' "$from" "$to" "$text" "$@")"
  if ! curl -sS -f -m 5 -K - -H 'Content-Type: application/json' -d "$body" \
      "${GRAFANA_URL:-http://127.0.0.1:3000}/api/annotations" >/dev/null 2>&1 \
      <<<"user = \"admin:${pw//\"/\\\"}\""; then
    if [[ "$GRAFANA_WARNED" == 0 ]]; then warn "Grafana annotation failed (GRAFANA_ANNOTATE=0 to skip)"; fi
    GRAFANA_WARNED=1
  fi
  return 0
}
