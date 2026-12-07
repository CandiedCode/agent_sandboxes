#!/usr/bin/env bash
# Hot-swap the sandbox's policy to a preset (baseline | testbed | doh | file.yaml).
# Only network_policies change on a live sandbox; filesystem/landlock/process are fixed
# at creation, so all presets keep them identical.
source "$(dirname "$0")/lib.sh"
f="$(policy_file "${1:?usage: policy.sh <baseline|testbed|doh|file.yaml>}")"
openshell policy lint "$f"
openshell policy set "$SANDBOX" --policy "$f" --wait
record_preset "$f"
openshell policy list "$SANDBOX" | head -n 5
