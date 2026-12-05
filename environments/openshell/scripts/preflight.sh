#!/usr/bin/env bash
# Check the host before setup: OpenShell gateway, Docker, kernel features, vLLM, secrets.
# Exits non-zero on the first hard failure; prints warnings for soft ones.
source "$(dirname "$0")/lib.sh"

need openshell "make openshell/install"
need docker
need curl
need python3
need openssl

log "openshell: $(openshell --version)"
grep -q 'Status: Connected' <<<"$(openshell status 2>&1)" \
  || die "gateway not connected: run 'openshell status' / 'journalctl --user -u openshell-gateway -n 50'"

dv="$(docker version --format '{{.Server.Version}}' 2>/dev/null)" || die "docker daemon not reachable"
[[ "${dv%%.*}" -ge 28 ]] || die "Docker Engine $dv < 28.0 (OpenShell support matrix)"
log "docker: $dv"

grep -qw landlock /sys/kernel/security/lsm 2>/dev/null \
  || die "Landlock LSM not enabled (policies use landlock.compatibility: hard_requirement)"
log "kernel: $(uname -r), LSMs: $(cat /sys/kernel/security/lsm)"

VLLM_API_KEY="$(env_get VLLM_API_KEY)"
[[ -n "$VLLM_API_KEY" ]] || die "VLLM_API_KEY not set (environments/.env)"

code="$(curl -s -o /dev/null -w '%{http_code}' -m 5 -H "Authorization: Bearer $VLLM_API_KEY" "$VLLM_HOST_URL/v1/models" || true)"
if [[ "$code" == 200 ]]; then
  log "vLLM: $VLLM_HOST_URL answers (200)"
else
  warn "vLLM at $VLLM_HOST_URL returned '$code'. Start it: (cd environments && docker compose up -d vllm). Hermes chat will fail until it is up."
fi

for port in "$ECHO_PORT" "$PROXY_PORT"; do
  if grep -q LISTEN <<<"$(ss -ltn "sport = :$port")" && ! lab_pid_alive "$LAB_DIR/echo.pid" && ! lab_pid_alive "$LAB_DIR/proxy.pid"; then
    die "port $port is taken by something other than the lab servers"
  fi
done

CHECK=1 "$OS_DIR/scripts/gateway-config.sh" || true
if ! grep -q LISTEN <<<"$(ss -ltn 'sport = :4317')"; then
  warn "otel-lgtm not listening on :4317: OCSF events won't reach Loki. (cd environments && docker compose up -d otel-lgtm)"
fi

log "preflight OK"
