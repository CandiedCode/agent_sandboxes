#!/usr/bin/env bash
# chat.sh             interactive Hermes CLI in the sandbox
# chat.sh --shell     interactive login shell in the sandbox (run `hermes` there)
# chat.sh "prompt"    one-shot Hermes prompt
#
# Not `openshell sandbox connect`: that attaches to the sandbox's main process, which
# is `sleep infinity` here, so it shows nothing and looks hung. `sandbox exec --tty`
# starts a new process with a terminal instead.
source "$(dirname "$0")/lib.sh"

case "${1:-}" in
  "")      exec openshell sandbox exec -n "$SANDBOX" --tty -- bash -lc 'exec hermes' ;;
  --shell) exec openshell sandbox exec -n "$SANDBOX" --tty -- bash -l ;;
  *)       exec openshell sandbox exec -n "$SANDBOX" --no-login-shell --no-tty -- hermes chat -q "$*" ;;
esac
