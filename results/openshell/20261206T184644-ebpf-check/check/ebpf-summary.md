# eBPF trace: preset `check`

Kernel-level view of the sandbox (bpftrace, `ebpf/net-exec.bt`), independent of OpenShell's own logs. See ebpf.md for how to read it. Query names and URL paths are not visible here.

| Stage | Programs started in the workload | Workload TCP connects | Supervisor TCP connects | DNS sends from the sandbox | Upstream DNS sends by systemd-resolved (host-wide) | Failed socket() calls in the sandbox |
|---|---|---|---|---|---|---|
| probe | 6 | 0 | 0 | 3 | 1 | 0 |

## probe

- **Programs (workload):** `bash` ×2, `sleep` ×2, `getent` ×1, `python3` ×1
- **TCP connects:** none
- **DNS sends:** `workload -> 127.0.0.53:53` ×2, `supervisor -> 127.0.0.53:53` ×1, `host-resolver -> 2600:6c61:2f0:8240::1:53` ×1
- **Failed socket() calls:** none
