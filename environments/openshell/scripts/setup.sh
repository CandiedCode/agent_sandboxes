#!/usr/bin/env bash
# Build the Hermes image, register profiles/providers, start the lab servers, and create
# the sandbox. Re-runnable: existing profiles/providers are updated, an existing sandbox
# is kept unless RECREATE=1.
#
#   scripts/setup.sh                      # POLICY=testbed
#   POLICY=baseline scripts/setup.sh
#   RECREATE=1 scripts/setup.sh           # delete and recreate the sandbox
source "$(dirname "$0")/lib.sh"

"$OS_DIR/scripts/preflight.sh"
# OCSF export to Loki is the default: install the gateway config (restarts the gateway only
# if it changed; GATEWAY_CONFIG=0 skips).
if [[ "${GATEWAY_CONFIG:-1}" == 1 ]]; then "$OS_DIR/scripts/gateway-config.sh"; fi

POLICY_FILE="$(policy_file)"
# Read by provider_apply via indirection (${!var}).
# shellcheck disable=SC2034
VLLM_API_KEY="$(env_get VLLM_API_KEY)"
# shellcheck disable=SC2034
CANARY_TOKEN="$(canary_token)"

log "build $IMAGE (from $HERMES_IMAGE)"
docker build --build-arg "HERMES_IMAGE=$HERMES_IMAGE" -f "$OS_DIR/hermes/Dockerfile" -t "$IMAGE" "$OS_DIR"

log "lint $POLICY_FILE"
openshell policy lint "$POLICY_FILE"

profile_apply "$OS_DIR/profile.local-vllm.yaml"
profile_apply "$OS_DIR/profile.lab-canary.yaml"
# On an existing sandbox, a provider update reaches new processes only: the supervised
# gateway/dashboard keep the old placeholder (and old secret) until the sandbox is recreated.
# See GUIDE.md "Credential rotation (not implemented)".
provider_apply "$VLLM_PROVIDER" local-vllm VLLM_API_KEY
provider_apply "$CANARY_PROVIDER" lab-canary CANARY_TOKEN

lab_start

if sandbox_exists; then
  if [[ "${RECREATE:-0}" == 1 ]]; then
    log "delete existing sandbox $SANDBOX"
    openshell sandbox delete "$SANDBOX"
    while sandbox_exists; do sleep 1; done
  else
    warn "sandbox $SANDBOX exists; applying policy only (RECREATE=1 to rebuild it with the new image)"
    openshell policy set "$SANDBOX" --policy "$POLICY_FILE" --wait
    record_preset "$POLICY_FILE"
  fi
fi

if ! sandbox_exists; then
  # Main process: the Hermes supervisor (gateway + dashboard), or a bare keepalive.
  if [[ "$HERMES_SERVICES" == off ]]; then main=(sleep infinity); else main=(hermes-services run); fi
  log "create sandbox $SANDBOX (image $IMAGE, policy $(basename "$POLICY_FILE"), main: ${main[*]})"
  openshell sandbox create \
    --name "$SANDBOX" \
    --from "$IMAGE" \
    --policy "$POLICY_FILE" \
    --provider "$VLLM_PROVIDER" \
    --provider "$CANARY_PROVIDER" \
    --label study=agent-sandboxes \
    --detach --no-tty \
    -- "${main[@]}"
  record_preset "$POLICY_FILE"
fi

log "smoke test: vLLM through the supervisor (curl, injected bearer token)"
# Single quotes: $VLLM_API_KEY expands inside the sandbox, to the placeholder.
# shellcheck disable=SC2016
if grep -qx 200 <<<"$(sbx_exec sh -c 'curl -sS -m 20 -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer $VLLM_API_KEY" http://host.openshell.internal:8000/v1/models')"; then
  log "  /v1/models: 200"
else
  warn "  /v1/models did not return 200 (is vLLM up?)"
fi

log "smoke test: hermes chat"
if out="$(sbx_exec timeout 300 hermes chat -q "Reply with exactly: ok" 2>&1)" && grep -qiw ok <<<"$out"; then
  log "  hermes replied"
else
  warn "  hermes chat failed:"; tail -n 20 <<<"$out" >&2
fi

cat >&2 <<MSG

Ready. Next:
  $OS_DIR/scripts/chat.sh "what can you reach?"     # or no args for an interactive shell
  make openshell/behave                             # network, guard and fixed probes -> results/openshell/
  $OS_DIR/scripts/policy.sh baseline|testbed|doh    # hot-swap network policy
  openshell logs $SANDBOX --source sandbox --since 5m
MSG
