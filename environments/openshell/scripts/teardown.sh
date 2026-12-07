#!/usr/bin/env bash
# Delete the sandbox and stop the lab servers.
#   PROVIDERS=1 scripts/teardown.sh   also delete the providers (profiles are kept)
source "$(dirname "$0")/lib.sh"
if sandbox_exists; then
  log "delete sandbox $SANDBOX"
  openshell sandbox delete "$SANDBOX"
fi
lab_stop
if [[ "${PROVIDERS:-0}" == 1 ]]; then
  log "delete providers $VLLM_PROVIDER $CANARY_PROVIDER"
  openshell provider delete "$VLLM_PROVIDER" "$CANARY_PROVIDER" || true
fi
