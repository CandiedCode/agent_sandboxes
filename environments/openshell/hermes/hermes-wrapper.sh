#!/bin/sh
# /usr/local/bin/hermes: load the Hermes environment, then exec the real CLI.
# (exec keeps the process attributed to the Python interpreter for network policy.)
# shellcheck source=/dev/null
. /etc/hermes-env.sh
exec /opt/hermes/.venv/bin/hermes "$@"
