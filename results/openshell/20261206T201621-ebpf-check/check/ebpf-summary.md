# eBPF trace: preset `check`

Kernel-level view of the sandbox (bpftrace, `ebpf/net-exec.bt`), independent of OpenShell's own logs. See environments/openshell/ebpf/ebpf.md for how to read it. Query names and URL paths are not visible here.

| Stage | Programs started in the workload | Workload TCP connects | Supervisor TCP connects | DNS sends from the sandbox | Upstream DNS sends by systemd-resolved (host-wide) | Refused network calls in the sandbox |
|---|---|---|---|---|---|---|
| probe | 11 | 1 | 1 | 6 | 1 | 2 |

## probe

- **Programs (workload):** `bash` ×3, `sleep` ×3, `sh` ×1, `getent` ×1, `curl` ×1, `dig` ×1, `python3` ×1
- **TCP connects:** `workload -> 127.0.0.1:45179` ×1, `supervisor -> 172.66.147.243:443` ×1
- **TCP results:** `workload -> 127.0.0.1:45179 established` ×1, `supervisor -> 172.66.147.243:443 established` ×1
- **TCP data (closed connections):** `supervisor -> 172.66.147.243:443` ×1: sent 1662 B, received 6898 B, `workload -> 127.0.0.1:45179` ×1: sent 1774 B, received 3492 B
- **DNS sends:** `workload -> 127.0.0.53:53` ×4, `supervisor -> 127.0.0.53:53` ×2, `host-resolver -> 192.168.1.1:53` ×1
- **Refused network calls:** `workload dig connect inet/dgram -> 8.8.8.8:53 errno=13` ×1, `workload python3 sendto inet/dgram -> 1.1.1.1:443 errno=89` ×1
