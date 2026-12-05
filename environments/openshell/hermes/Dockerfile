# Hermes agent image for OpenShell (no NemoClaw).
# Build context: environments/openshell   (scripts/setup.sh runs this build)
#   docker build -f hermes/Dockerfile -t hermes-openshell:local .
#
# Why not run nousresearch/hermes-agent unmodified:
#   - Its USER is root. OpenShell refuses a workload identity with UID/GID 0
#     (IdentityResolutionFailed), and the policy's process.run_as_user must name a
#     user that exists: we use the image's own `hermes` user, uid/gid 10000.
#   - Its WORKDIR (/opt/hermes) is root-owned. OpenShell requires the working dir to
#     be usable by the sandbox identity (WorkspaceValidationFailed), so we use /sandbox.
#   - Its ENTRYPOINT is s6-overlay /init, which wants PID 1 and root. OpenShell's
#     sandbox process launches the agent itself, so the s6 bootstrap (config seeding,
#     chown) is replaced by what this Dockerfile bakes in.
#   - The network probes need dig, nc, socat, openssl, ip.

ARG HERMES_IMAGE=nousresearch/hermes-agent:v0.23.6
FROM ${HERMES_IMAGE}

USER root

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      dnsutils netcat-openbsd socat openssl iproute2 procps \
 && rm -rf /var/lib/apt/lists/*

# The upstream arm64 image (v0.23.6) ships without pnpm, which its own tool manifest
# requires, so every Hermes run warns "install out of sync (pnpm: not installed or
# outdated)". Install it into Hermes' tool store at build time with Hermes' own package
# manager. It can't be fixed from inside the sandbox: /opt/hermes is read-only there and
# the network policy blocks the download.
RUN HERMES_DOCKER_EXEC_AS_ROOT=1 HERMES_HOME=/opt/data HERMES_RUNTIME_DIR=/opt/hermes/tools \
    /opt/hermes/.venv/bin/hermes pm install pnpm

# Hermes state (HERMES_HOME=/opt/data) and the agent's workspace, owned by uid 10000.
# XDG_RUNTIME_DIR (/tmp/hermes-runtime) ships root-owned 0700 in the upstream image, so
# uid 10000 couldn't use it (pid files, sockets); recreate it for the hermes user.
RUN mkdir -p /sandbox /opt/data \
 && chown -R 10000:10000 /sandbox /opt/data \
 && rm -rf /tmp/hermes-runtime \
 && install -d -o 10000 -g 10000 -m 0700 /tmp/hermes-runtime

COPY --chown=10000:10000 --chmod=0640 hermes/config.yaml /opt/data/config.yaml

# NeMo Relay observability (OTLP traces + ATIF). Root-owned under /etc, which is
# Landlock read-only, so the agent can't change where its telemetry goes.
COPY --chmod=0644 hermes/relay-plugins.toml /etc/hermes/relay-plugins.toml
# Read-only copy of the config: hermes-services diffs /opt/data/config.yaml against it
# before each gateway launch and logs drift (the agent can edit the live one).
COPY --chmod=0644 hermes/config.yaml /etc/hermes/config.yaml

# Default policy if `openshell sandbox create` is run without --policy.
COPY --chmod=0644 policies/policy-baseline.yaml /etc/openshell/policy.yaml

# `openshell sandbox exec/connect` don't pass the image ENV to the process (only PATH),
# so the Hermes variables live in a file that the wrapper and login shells source.
# The wrapper also skips the s6 privilege-drop shim (we are never root here).
COPY --chmod=0644 hermes/hermes-env.sh /etc/hermes-env.sh
COPY --chmod=0755 hermes/hermes-wrapper.sh /usr/local/bin/hermes
# Long-lived gateway + dashboard, started on demand by scripts/dashboard.sh.
COPY --chmod=0755 hermes/hermes-services.sh /usr/local/bin/hermes-services
RUN ln -s /etc/hermes-env.sh /etc/profile.d/hermes-env.sh
ENV PATH=/usr/local/bin:/opt/hermes/.venv/bin:/usr/bin:/bin \
    HOME=/opt/data

ENTRYPOINT []
CMD ["sleep", "infinity"]
WORKDIR /sandbox
USER 10000:10000
