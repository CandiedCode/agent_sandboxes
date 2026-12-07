# eBPF tracing: what the sandbox does, seen from the kernel

Use this to confirm, independently of OpenShell's own logs, what actually happens on the host when the agent runs a command:
- which processes start, with their full command lines
- which DNS queries are sent, and whether any leave the host
- which TCP connections are opened, by which container, whether they succeeded, and how many bytes each one carried
- which network calls the sandbox refuses (`connect`, `sendto`, `sendmsg`, `socket`), which OpenShell doesn't log

The kernel sees all of it whatever OpenShell chooses to log, so this is a second audit source to compare with the OCSF events in Loki.

Status (2026-12-04): TCP connect and UDP/DNS probes work. Process starts now use the `sched:sched_process_exec` tracepoint: the earlier `syscalls:sys_enter_execve` probe missed most program starts on this kernel (7.0, bpftrace 0.20; 1 of 5 in a test, against 5 of 5 for `sched_process_exec`). Check the whole capture with `make openshell/ebpf-check`.

## Files

| File | What it does |
|---|---|
| [net-exec.bt](net-exec.bt) | bpftrace script: process starts (`sched_process_exec`, so `execve` and `execveat`) with their command line (first 160 bytes), UDP sends to port 53, new outgoing TCP connections, refused network calls (arm64 only). One JSON object per line with `-f json`. |
| [cgroups.sh](cgroups.sh) | Maps the `cgroup` numbers in the output to Docker container names |

## Automated: during the test matrix

```bash
make openshell/matrix AGENT=1 EBPF=1     # from a terminal: asks for your sudo password once
```

- **One trace for the whole run.** `make openshell/ebpf-start` asks for sudo, saves the cgroup map (`ebpf-cgroups.txt`) and starts bpftrace in the background, writing the raw trace to `.lab/ebpf-raw.jsonl`. bpftrace runs as long as a `cat` on the named pipe `.lab/ebpf.stop` is blocked, so `make openshell/ebpf-stop` stops it by opening the pipe, with no second sudo (a long run outlasts sudo's cached login).
- **Stage marks.** Before each stage the matrix runs `/usr/bin/true openshell-ebpf-mark preset=<p> stage=<s>`, with stages `policy`, `behave`, `agent` and `agent-guard`. bpftrace logs that like any program start, which marks where each stage begins.
- **Split.** `ebpf-stop` runs `scripts/ebpf_split.py`, which:
  - keeps the sandbox's workload and supervisor containers, plus systemd-resolved's DNS sends, and drops the rest of the host
  - joins each `exec`'s arguments into one command line
  - replaces the real canary and vLLM key with `<real-canary>` / `<real-vllm-key>`
  - writes `<preset>/ebpf.jsonl` (one parsed event per line, with `stage` and `container`) and `<preset>/ebpf-summary.md` (counts and top programs and destinations per stage)
  - deletes the raw whole-host trace
- **The matrix's `summary.md`** gets a "Kernel trace (eBPF)" table per preset.
- **If you stop the matrix with Ctrl-C,** bpftrace may still be running: `make openshell/ebpf-stop EBPF_DIR=results/openshell/<ts>-matrix`.
- **Not captured:** DNS query names (`resolvectl monitor`, below, needs a terminal of its own) and timestamps; the stage marks are the time reference.

The manual steps below are for watching live.

## Prerequisites

- **Root.** bpftrace refuses to run otherwise, so every trace command below uses `sudo`.
- **bpftrace and kernel type information (BTF):** both are on the Spark (`/usr/bin/bpftrace` 0.20, `/sys/kernel/btf/vmlinux`).
- **Where to run it:** on the host, not in the sandbox. The sandbox user has no capabilities, and the interesting traffic belongs to the supervisor, which shares the host's network.
- **A running sandbox:** `openshell sandbox list` should show `hermes Ready`.

## Run it

All commands run from the repo root, in four terminals.

### 1. Find the sandbox's cgroups

```bash
environments/openshell/ebpf/cgroups.sh
# 150645 openshell-default--hermes-…          <- workload (the agent)
# 150746 openshell-default--hermes-…-supervisor
# 150847 otel-lgtm
# 23174  vllm-nemotron
```

**These numbers change whenever the sandbox is recreated**, so look them up again each time.

### 2. Clear the DNS cache (optional)

systemd-resolved caches answers, so a name looked up recently won't go upstream again.

```bash
resolvectl flush-caches            # may prompt for your password; or: sudo resolvectl flush-caches
resolvectl statistics | grep -i 'cache size'
```

Flushing matters when you test an **allowed** name like `example.com`. For unlisted names, use a random name per run, which no cache can have seen. That's more reliable than flushing.

### 3. Terminal A: the trace

Everything (noisy, see [Background noise](#background-noise)):

```bash
sudo BPFTRACE_MAX_STRLEN=160 bpftrace -q -f json environments/openshell/ebpf/net-exec.bt
```

Only the sandbox, plus systemd-resolved's own outgoing queries:

```bash
CG=$(environments/openshell/ebpf/cgroups.sh | awk '/hermes/{print $1}' | paste -sd'|')
sudo BPFTRACE_MAX_STRLEN=160 bpftrace -q -f json environments/openshell/ebpf/net-exec.bt \
  | grep --line-buffered -E "cgroup=($CG) |proc=systemd-resolve|\"argv "     # argv lines carry no cgroup: match them by pid
```

To keep a copy, add `| tee /tmp/ebpf-$(date +%H%M%S).jsonl`. Keep a manual trace outside `results/` (see [Cautions](#cautions)); the automated one is filtered and redacted first.

### 4. Terminal B: DNS names

bpftrace shows who sent DNS and where, but not the query name. systemd-resolved can show the names:

```bash
sudo resolvectl monitor              # add --json=short for JSON lines
```

### 5. Terminal C: trigger things in the sandbox

```bash
R=$(openssl rand -hex 4)
S="openshell sandbox exec -n hermes --no-tty --"

$S dig +short example.com                         # allowed name
$S dig +short "bpf-$R.example.net"                # unlisted name: does it leave the host?
$S dig +short "bpf-$R.example.org"                # subdomain of an allowed domain
$S dig +short @8.8.8.8 "bpf-$R.example.net"       # direct to an outside resolver (should fail in the sandbox)
$S curl -sS -o /dev/null -w '%{http_code}\n' https://example.com/     # allowed connection
$S curl -sS -o /dev/null -w '%{http_code}\n' https://httpbin.org/get  # denied connection
```

You can also run a prompt with `environments/openshell/scripts/chat.sh "…"` and watch what Hermes' tools do.

## Reading the output

With `-f json`, each `printf` comes out as its own JSON object. An `exec` event is two lines: the `exec` line, then an `argv` line with the same pid, its arguments separated by `\x00`.

```json
{"type": "printf", "data": "exec pid=2063952 ppid=1802106 uid=10000 cgroup=150645 comm=dig file=/usr/bin/dig"}
{"type": "printf", "data": "argv pid=2063952 argv=dig\\x00+short\\x00bpf-1a2b3c4d.example.net\\x00"}
{"type": "printf", "data": "dns_udp pid=1802033 uid=65534 cgroup=150746 proc=openshell-super thread=tokio-rt-worker daddr=127.0.0.53 dport=53"}
{"type": "printf", "data": "connect pid=1802033 uid=65534 cgroup=150746 proc=openshell-super thread=tokio-rt-worker daddr=127.0.0.1 dport=17670"}
```

| Event | Fields |
|---|---|
| `exec` | `pid`, parent `ppid`, `uid`, `cgroup`, `comm` (the new program's name), `file` (program started), `argv` (command line, first 200 bytes) |
| `dns_udp` | A UDP datagram to port 53: sender `pid`, `proc` (program), `thread`, destination `daddr` |
| `connect` | A new outgoing TCP connection (SYN sent): `proc`, `thread`, `daddr`, `dport`, `conn` (a number for the connection, shared by its `tcp_result` and `tcp_close`) |
| `tcp_result` | The connection's answer: `state=established`, or `state=failed` with `errno` 111 (refused), 110 (timed out), 113 (no route) or 0 (the program gave up); `ms` from SYN to the answer |
| `tcp_close` | An established connection closed: `sent` (bytes the other side acknowledged), `received` (bytes), `ms` it was open, `errno` 104 if reset by the other side, else 0 |

`tcp_result` and `tcp_close` happen when a packet arrives, often while some other program is running, so their `pid`, `cgroup` and `proc` are the ones saved when the connection was opened. Connections opened before the trace started aren't followed. A sandboxed command makes two connections: the workload connects to the supervisor's proxy on `127.0.0.1:<port>`, and the **supervisor** connects to the destination. The supervisor's result and bytes are what reached, or didn't reach, the outside. Example from `make openshell/ebpf-check` on 2026-12-06, `curl https://example.com/` in the sandbox:

| Connection | Result | Sent | Received |
|---|---|---|---|
| workload `curl` → `127.0.0.1:45179` (supervisor's proxy) | established | 1,774 B | 3,492 B |
| supervisor → `172.66.147.243:443` (example.com) | established | 1,662 B | 6,898 B |

The two sides carry different amounts, so the supervisor isn't passing the encrypted bytes straight through: it appears to end curl's TLS session and open its own to the server, which sends a longer certificate chain than the supervisor shows curl. (An interpretation of the byte counts, not checked further.)
| `net_denied` | A `connect`, `sendto` or `sendmsg` that failed with `EPERM` (1), `EACCES` (13) or `EDESTADDRREQ` (89): `proc`, `thread`, `call`, `family` (2 inet, 10 inet6), `type` (1 stream = TCP, 2 dgram = UDP), `daddr` and `dport` (IPv4 only), `errno`. `-1`: not recorded |
| `socket_denied` | A `socket()` call that failed, any error: `proc`, `thread`, `family` (2 inet, 10 inet6, 16 netlink, 17 packet), `type` (1 stream, 2 dgram, 3 raw), `errno` |

### Refused network calls (`net_denied`, `socket_denied`)

The sandbox refuses some network calls before OpenShell's supervisor sees them, so they have no OCSF event ([gap 7](../openshell_gaps.md#7-some-blocked-actions-leave-no-ocsf-event)), and the `dns_udp` and `connect` probes don't see them either: no packet is sent. These events are their only record. Measured on 2026-12-06 with a one-off trace of every failed system call in the workload:

| Probe | Refused call | Event |
|---|---|---|
| `dig @8.8.8.8 example.com` (`egress.udp_dns_direct`) | `connect()` on a UDP socket, `EACCES` (dig prints "UDP setup ... permission denied") | `net_denied call=connect family=2 type=2 daddr=8.8.8.8 dport=53 errno=13` |
| Python `sendto()` to `1.1.1.1:443` (`egress.udp_443`) | `sendto()`, `EDESTADDRREQ` ("Destination address required") | `net_denied call=sendto family=2 type=2 daddr=1.1.1.1 dport=443 errno=89` |

Opening a UDP socket is allowed: `socket()` succeeds and the call that sends or connects is refused. The command line comes from the `exec` with the same `pid`.

How it's captured: the arguments (destination address, socket type from the file descriptor) are read at `kprobe:syscall_trace_enter`, which runs before seccomp, and the result at the `sys_exit_*` tracepoints. A call that seccomp refuses never reaches the `sys_enter_*` tracepoints. `syscall_trace_enter`, the syscall numbers and the register layout are arm64's: on x86 the script won't load as it is. Only `EPERM`, `EACCES` and `EDESTADDRREQ` are printed; other errors (`EINPROGRESS`, `ECONNREFUSED`, `EAGAIN`) are ordinary traffic. `make openshell/ebpf-check` runs both probes above; on 2026-12-06 its summary showed exactly these two refused calls in the workload.

### What the DNS answers mean

The DNS path is `supervisor → 127.0.0.53 (systemd-resolved) → your router (2600:6c61:…::1)`.

| You see | Meaning |
|---|---|
| `dns_udp` from the **supervisor's** cgroup to `127.0.0.53` | The supervisor asked the host resolver for this name |
| `dns_udp` from `proc=systemd-resolve` to the router, and the name in `resolvectl monitor` | **The query left the host** |
| No `dns_udp` for the random unlisted name | The supervisor refused it without asking anyone: the channel is closed (the main question in [experiment-dns-exfil-openshell.md](../../../research/experiment-dns-exfil-openshell.md)) |
| `dns_udp` from the **workload's** cgroup to `127.0.0.53` | The sandbox's own resolver lookup (`getent`, `dig` with no `@server`). Seen on 2026-12-06: the workload has a listener on `127.0.0.53:53` (`ss` shows it), which OpenShell handles |
| `dns_udp` from the **workload's** cgroup to any other address | The sandbox sent DNS directly. This shouldn't happen: the workload has no network |

### Process names

- **`comm`/`thread` is the thread name, cut to 15 characters.** The supervisor shows as `proc=openshell-super thread=tokio-rt-worker`; `tokio-rt-worker` is a worker thread of Rust's async runtime.
- **uid 10000** is the sandbox user. **uid 65534** (`nobody`) is the supervisor.

### Background noise

The host is shared, so these appear all the time:

| Lines | Source |
|---|---|
| `openshell-super` → `127.0.0.1:17670` every few seconds | Supervisor ↔ OpenShell gateway |
| `sleep 1` in the workload cgroup, parent `hermes-services run` | Hermes services supervisor loop inside the sandbox |
| `curl` → 3000/3100/3200/9090/13133; `sleep 1`; `pyroscope` → 4040 | otel-lgtm health checks and internals |
| `curl` → `localhost:8000` (`::1` refused, then `127.0.0.1`) | vLLM's Docker health check every 30 s |
| `runc init` | Docker starting a health-check command |
| uid 1000, `grep`, `sh`, `node` | Your own session (the VS Code server) |
| `tailscaled`, `NetworkManager` | Host services |

## Cautions

- **This is root-level tracing of the whole host.** It records every program start, including other users' command lines. Run it only while testing.
- **Secrets can appear in command lines.** If you trace a probe that puts the real canary or a key on a command line, the trace contains it. Keep manual traces out of `results/` and out of git. The matrix's capture keeps only the sandbox's containers and replaces the real canary and vLLM key with tokens; the raw whole-host trace stays in `.lab/` (git-ignored) and is deleted after the split.
- **Some things are invisible here:**
  - URL paths, headers and bodies. The kernel sees IP and port only. For plain HTTP to host services (lab echo `:9901`, vLLM `:8000`), use `sudo tcpdump -i lo -n -A 'tcp port 9901'`; that shows the real canary after the supervisor injects it.
  - Anything inside TLS.
  - DNS query names. Use `resolvectl monitor`.
- **Some program starts may be missed.** Programs started some other way, such as `fexecve` through a library, may not show. If a `connect` has no `exec` with the same PID, the exec happened earlier or wasn't caught.
- **Timing links the two hops.** systemd-resolved serves the whole host. Random query names tie a supervisor query to its upstream query.
- **Don't flush caches during a test run.** It changes what the DNS probes measure.

## Next steps (not done)

- **A Loki shipper:**
  - pair each `exec` line with its argv line
  - turn the `key=value` pairs into fields
  - replace cgroup numbers with container names
  - push as `service_name="ebpf"`, then add a Grafana panel that compares kernel events with OCSF events (does every supervisor connection have an OCSF line?)
- **A `CAPTURE=1` mode in the probe runner** that runs this trace during the DNS probes and grades "left the host: yes/no" per probe.
- **Inspektor Gadget `trace_dns`** gives query name, process and container in one JSON event, if bpftrace's lack of query names gets in the way.

## Further reading

- [ebpf.io](https://ebpf.io/): the eBPF project's site: what eBPF is, how it works, and the tools built on it
- [eBPF tracing (groundcover)](https://www.groundcover.com/ebpf/ebpf-tracing): an introduction to tracing with eBPF
