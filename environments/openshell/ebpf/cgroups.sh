#!/usr/bin/env bash
# Map the cgroup ids in bpftrace output (the `cgroup` builtin) to Docker container names.
# A cgroup id is the inode number of the container's cgroup directory.
#   ebpf/cgroups.sh            # "<cgroup id> <container name>" per running container
set -euo pipefail
for dir in /sys/fs/cgroup/system.slice/docker-*.scope; do
  [[ -e "$dir" ]] || continue
  cid="${dir##*/docker-}"; cid="${cid%.scope}"
  printf '%s %s\n' "$(stat -c %i "$dir")" "$(docker inspect -f '{{.Name}}' "${cid:0:12}" 2>/dev/null | sed 's#^/##')"
done
