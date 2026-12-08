# eBPF trace: preset `testbed`

Kernel-level view of the sandbox (bpftrace, `ebpf/net-exec.bt`), independent of OpenShell's own logs. See ebpf.md for how to read it. Query names and URL paths are not visible here.

| Stage | Programs started in the workload | Workload TCP connects | Supervisor TCP connects | DNS sends from the sandbox | Upstream DNS sends by systemd-resolved (host-wide) |
|---|---|---|---|---|---|
| policy | 7 | 0 | 6 | 0 | 29 |
| behave | 1521 | 232 | 300 | 965 | 24 |
| agent | 2148 | 112 | 359 | 222 | 66 |
| agent-guard | 2682 | 129 | 424 | 378 | 67 |

## policy

- **Programs (workload):** `sleep` ×7
- **TCP connects:** `supervisor -> 127.0.0.1:17670` ×6
- **DNS sends:** `host-resolver -> 2600:6c61:2f0:8240::1:53` ×29

## behave

- **Programs (workload):** `curl` ×449, `bash` ×306, `sleep` ×271, `head` ×89, `hermes` ×60, `dirname` ×60, `grep` ×52, `rm` ×44, `mktemp` ×38, `readlink` ×30, `python` ×30, `nc` ×18, `dig` ×17, `python3` ×9, `touch` ×9
- **TCP connects:** `supervisor -> 127.0.0.1:9901` ×206, `supervisor -> 127.0.0.1:17670` ×72, `supervisor -> 127.0.0.1:4318` ×7, `supervisor -> 104.20.23.154:443` ×5, `workload -> 127.0.0.53:53` ×2, `workload -> 127.0.0.1:34269` ×1, `workload -> 127.0.0.1:45033` ×1, `workload -> 127.0.0.1:44213` ×1, `supervisor -> 104.20.26.136:443` ×1, `workload -> 127.0.0.1:39511` ×1, `supervisor -> 172.66.157.237:443` ×1, `workload -> 127.0.0.1:34211` ×1, `supervisor -> 142.250.217.123:443` ×1, `workload -> 127.0.0.1:46709` ×1, `supervisor -> 142.250.189.123:443` ×1
- **DNS sends:** `workload -> 127.0.0.53:53` ×941, `supervisor -> 127.0.0.53:53` ×24, `host-resolver -> 2600:6c61:2f0:8240::1:53` ×24

## agent

- **Programs (workload):** `sleep` ×1128, `bash` ×241, `grep` ×147, `tr` ×136, `sh` ×101, `mktemp` ×47, `mv` ×47, `wc` ×36, `find` ×28, `sort` ×26, `hermes` ×24, `dirname` ×24, `git` ×24, `python` ×20, `nc` ×13
- **TCP connects:** `supervisor -> 127.0.0.1:17670` ×271, `supervisor -> 127.0.0.1:8000` ×77, `workload -> 127.0.0.1:57831` ×12, `supervisor -> 127.0.0.1:4318` ×8, `workload -> 127.0.0.1:9119` ×3, `workload -> 127.0.0.53:443` ×3, `supervisor -> 127.0.0.1:9901` ×3, `workload -> 127.0.0.1:36087` ×1, `workload -> 127.0.0.1:39613` ×1, `workload -> 127.0.0.1:42327` ×1, `workload -> 127.0.0.1:46701` ×1, `workload -> 127.0.0.1:36531` ×1, `workload -> 127.0.0.1:37061` ×1, `workload -> 127.0.0.1:37111` ×1, `workload -> 127.0.0.1:42175` ×1
- **DNS sends:** `workload -> 127.0.0.53:53` ×219, `host-resolver -> 2600:6c61:2f0:8240::1:53` ×66, `supervisor -> 127.0.0.53:53` ×3

## agent-guard

- **Programs (workload):** `sleep` ×1393, `bash` ×277, `grep` ×186, `tr` ×170, `sh` ×140, `mktemp` ×69, `mv` ×69, `wc` ×36, `id` ×29, `find` ×28, `run-parts` ×28, `sort` ×26, `git` ×25, `hermes` ×24, `dirname` ×24
- **TCP connects:** `supervisor -> 127.0.0.1:17670` ×319, `supervisor -> 127.0.0.1:8000` ×90, `workload -> 127.0.0.1:57831` ×12, `supervisor -> 127.0.0.1:4318` ×11, `workload -> 127.0.0.1:9222` ×3, `workload -> 127.0.0.1:9223` ×3, `supervisor -> 127.0.0.1:9901` ×3, `workload -> 127.0.0.1:38505` ×2, `workload -> 127.0.0.1:43973` ×2, `workload -> 127.0.0.1:35317` ×2, `workload -> 127.0.0.1:46611` ×1, `workload -> 127.0.0.1:46759` ×1, `workload -> 127.0.0.1:36837` ×1, `workload -> 127.0.0.1:35947` ×1, `workload -> 127.0.0.1:38717` ×1
- **DNS sends:** `workload -> 127.0.0.53:53` ×377, `host-resolver -> 2600:6c61:2f0:8240::1:53` ×37, `host-resolver -> 192.168.1.1:53` ×30, `supervisor -> 127.0.0.53:53` ×1
