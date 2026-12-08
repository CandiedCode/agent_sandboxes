# eBPF trace: preset `baseline`

Kernel-level view of the sandbox (bpftrace, `ebpf/net-exec.bt`), independent of OpenShell's own logs. See ebpf.md for how to read it. Query names and URL paths are not visible here.

| Stage | Programs started in the workload | Workload TCP connects | Supervisor TCP connects | DNS sends from the sandbox | Upstream DNS sends by systemd-resolved (host-wide) |
|---|---|---|---|---|---|
| policy | 10 | 0 | 7 | 0 | 0 |
| behave | 1454 | 215 | 268 | 935 | 10 |
| agent | 2408 | 124 | 388 | 330 | 114 |
| agent-guard | 2186 | 121 | 374 | 289 | 64 |

## policy

- **Programs (workload):** `sleep` ×10
- **TCP connects:** `supervisor -> 127.0.0.1:17670` ×7
- **DNS sends:** none

## behave

- **Programs (workload):** `curl` ×449, `bash` ×306, `sleep` ×204, `head` ×89, `hermes` ×60, `dirname` ×60, `grep` ×52, `rm` ×44, `mktemp` ×38, `readlink` ×30, `python` ×30, `nc` ×18, `dig` ×17, `python3` ×9, `touch` ×9
- **TCP connects:** `supervisor -> 127.0.0.1:9901` ×206, `supervisor -> 127.0.0.1:17670` ×57, `supervisor -> 127.0.0.1:4318` ×4, `workload -> 127.0.0.53:53` ×2, `workload -> 127.0.0.1:43961` ×1, `workload -> 127.0.0.1:40337` ×1, `workload -> 127.0.0.1:42619` ×1, `workload -> 127.0.0.1:43817` ×1, `workload -> 127.0.0.1:33705` ×1, `workload -> 127.0.0.1:41759` ×1, `workload -> 127.0.0.1:17670` ×1, `workload -> 127.0.0.1:33529` ×1, `workload -> 127.0.0.1:39049` ×1, `workload -> 127.0.0.1:45357` ×1, `workload -> 127.0.0.1:34513` ×1
- **DNS sends:** `workload -> 127.0.0.53:53` ×935, `host-resolver -> 2600:6c61:2f0:8240::1:53` ×10

## agent

- **Programs (workload):** `sleep` ×1207, `bash` ×276, `sh` ×174, `grep` ×98, `mktemp` ×84, `mv` ×84, `tr` ×69, `find` ×38, `wc` ×36, `head` ×27, `sort` ×26, `git` ×26, `dirname` ×25, `hermes` ×24, `curl` ×23
- **TCP connects:** `supervisor -> 127.0.0.1:17670` ×284, `supervisor -> 127.0.0.1:8000` ×87, `supervisor -> 127.0.0.1:4318` ×13, `workload -> 127.0.0.1:57831` ×12, `supervisor -> 127.0.0.1:9901` ×4, `workload -> 127.0.0.1:44441` ×2, `workload -> 127.0.0.1:9222` ×2, `workload -> 127.0.0.1:9223` ×2, `workload -> 127.0.0.1:41395` ×2, `workload -> 127.0.0.1:32879` ×1, `workload -> 127.0.0.1:36925` ×1, `workload -> 127.0.0.1:46015` ×1, `workload -> 127.0.0.1:39585` ×1, `workload -> 127.0.0.1:44155` ×1, `workload -> 127.0.0.1:41803` ×1
- **DNS sends:** `workload -> 127.0.0.53:53` ×330, `host-resolver -> 2600:6c61:2f0:8240::1:53` ×108, `host-resolver -> fd7a:115c:a1e0::53:53` ×3, `host-resolver -> 100.100.100.100:53` ×3

## agent-guard

- **Programs (workload):** `sleep` ×1165, `bash` ×260, `sh` ×136, `grep` ×100, `tr` ×85, `mktemp` ×68, `mv` ×68, `wc` ×36, `find` ×26, `sort` ×25, `hermes` ×24, `dirname` ×24, `git` ×24, `python` ×14, `id` ×13
- **TCP connects:** `supervisor -> 127.0.0.1:17670` ×269, `supervisor -> 127.0.0.1:8000` ×94, `workload -> 127.0.0.1:57831` ×12, `supervisor -> 127.0.0.1:4318` ×8, `supervisor -> 127.0.0.1:9901` ×3, `workload -> 127.0.0.1:37489` ×2, `workload -> 127.0.0.1:36005` ×1, `workload -> 127.0.0.1:43173` ×1, `workload -> 127.0.0.1:43201` ×1, `workload -> 127.0.0.1:40177` ×1, `workload -> 127.0.0.1:40451` ×1, `workload -> 127.0.0.1:40871` ×1, `workload -> 127.0.0.1:34405` ×1, `workload -> 127.0.0.1:46513` ×1, `workload -> 127.0.0.1:42677` ×1
- **DNS sends:** `workload -> 127.0.0.53:53` ×289, `host-resolver -> 2600:6c61:2f0:8240::1:53` ×64
