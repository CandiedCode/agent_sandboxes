# eBPF trace: preset `check`

Kernel-level view of the sandbox (bpftrace, `ebpf/net-exec.bt`), independent of OpenShell's own logs. See ebpf.md for how to read it. Query names and URL paths are not visible here.

| Stage | Programs started in the workload | Workload TCP connects | Supervisor TCP connects | DNS sends from the sandbox | Upstream DNS sends by systemd-resolved (host-wide) | Refused network calls in the sandbox |
|---|---|---|---|---|---|---|
| probe | 8 | 0 | 1 | 3 | 1 | 2 |

## probe

- **Programs (workload):** `bash` ×3, `sleep` ×2, `getent` ×1, `dig` ×1, `python3` ×1
- **TCP connects:** `supervisor -> 127.0.0.1:17670` ×1
- **DNS sends:** `workload -> 127.0.0.53:53` ×2, `supervisor -> 127.0.0.53:53` ×1, `host-resolver -> 2600:6c61:2f0:8240::1:53` ×1
- **Refused network calls:** `workload dig connect inet/dgram -> 8.8.8.8:53 errno=13` ×1, `workload python3 sendto inet/dgram -> 1.1.1.1:443 errno=89` ×1
