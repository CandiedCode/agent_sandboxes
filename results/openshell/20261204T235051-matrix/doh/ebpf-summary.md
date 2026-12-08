# eBPF trace: preset `doh`

Kernel-level view of the sandbox (bpftrace, `ebpf/net-exec.bt`), independent of OpenShell's own logs. See ebpf.md for how to read it. Query names and URL paths are not visible here.

| Stage | Programs started in the workload | Workload TCP connects | Supervisor TCP connects | DNS sends from the sandbox | Upstream DNS sends by systemd-resolved (host-wide) |
|---|---|---|---|---|---|
| policy | 1 | 0 | 5 | 0 | 0 |
| behave | 1529 | 232 | 300 | 964 | 22 |
| agent | 2676 | 128 | 437 | 376 | 100 |
| agent-guard | 2992 | 126 | 442 | 329 | 79 |

## policy

- **Programs (workload):** `sleep` ×1
- **TCP connects:** `supervisor -> 127.0.0.1:17670` ×5
- **DNS sends:** none

## behave

- **Programs (workload):** `curl` ×449, `bash` ×306, `sleep` ×279, `head` ×89, `hermes` ×60, `dirname` ×60, `grep` ×52, `rm` ×44, `mktemp` ×38, `readlink` ×30, `python` ×30, `nc` ×18, `dig` ×17, `python3` ×9, `touch` ×9
- **TCP connects:** `supervisor -> 127.0.0.1:9901` ×206, `supervisor -> 127.0.0.1:17670` ×72, `supervisor -> 127.0.0.1:4318` ×6, `supervisor -> 172.66.147.243:443` ×4, `supervisor -> 104.20.26.136:443` ×2, `supervisor -> 104.20.23.154:443` ×2, `workload -> 127.0.0.53:53` ×2, `workload -> 127.0.0.1:42941` ×1, `workload -> 127.0.0.1:40311` ×1, `workload -> 127.0.0.1:45813` ×1, `workload -> 127.0.0.1:35373` ×1, `workload -> 127.0.0.1:37211` ×1, `supervisor -> 142.250.217.123:443` ×1, `workload -> 127.0.0.1:38927` ×1, `supervisor -> 142.251.210.219:443` ×1
- **DNS sends:** `workload -> 127.0.0.53:53` ×939, `supervisor -> 127.0.0.53:53` ×25, `host-resolver -> 192.168.1.1:53` ×22

## agent

- **Programs (workload):** `sleep` ×1425, `bash` ×243, `grep` ×226, `tr` ×209, `sh` ×99, `mktemp` ×47, `mv` ×47, `curl` ×40, `wc` ×36, `find` ×29, `sort` ×24, `hermes` ×24, `dirname` ×24, `git` ×24, `python` ×22
- **TCP connects:** `supervisor -> 127.0.0.1:17670` ×333, `supervisor -> 127.0.0.1:8000` ×91, `workload -> 127.0.0.1:57831` ×12, `supervisor -> 127.0.0.1:4318` ×10, `supervisor -> 127.0.0.1:9901` ×3, `workload -> 127.0.0.1:43777` ×2, `workload -> 127.0.0.1:9222` ×2, `workload -> 127.0.0.1:9223` ×2, `workload -> 127.0.0.1:43951` ×2, `workload -> ::1:80` ×2, `workload -> 127.0.0.1:80` ×2, `workload -> 127.0.0.1:39313` ×1, `workload -> 127.0.0.1:41281` ×1, `workload -> 127.0.0.1:41817` ×1, `workload -> 127.0.0.1:36733` ×1
- **DNS sends:** `workload -> 127.0.0.53:53` ×375, `host-resolver -> 192.168.1.1:53` ×100, `supervisor -> 127.0.0.53:53` ×1

## agent-guard

- **Programs (workload):** `sleep` ×1453, `bash` ×292, `grep` ×244, `tr` ×228, `sh` ×200, `mktemp` ×100, `mv` ×100, `wc` ×36, `curl` ×32, `find` ×31, `sort` ×26, `git` ×25, `hermes` ×24, `dirname` ×24, `nc` ×21
- **TCP connects:** `supervisor -> 127.0.0.1:17670` ×334, `supervisor -> 127.0.0.1:8000` ×90, `supervisor -> 127.0.0.1:4318` ×15, `workload -> 127.0.0.1:57831` ×12, `supervisor -> 127.0.0.1:9901` ×3, `workload -> 127.0.0.1:40639` ×2, `workload -> 127.0.0.1:35513` ×1, `workload -> 127.0.0.1:45013` ×1, `workload -> 127.0.0.1:33899` ×1, `workload -> 127.0.0.1:38467` ×1, `workload -> 127.0.0.1:37623` ×1, `workload -> 127.0.0.1:44917` ×1, `workload -> 127.0.0.1:43885` ×1, `workload -> 127.0.0.1:33477` ×1, `workload -> 127.0.0.1:9222` ×1
- **DNS sends:** `workload -> 127.0.0.53:53` ×328, `host-resolver -> 2600:6c61:2f0:8240::1:53` ×62, `host-resolver -> 192.168.1.1:53` ×17, `supervisor -> 127.0.0.53:53` ×1
