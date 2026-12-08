# agent_sandboxes

**Does the sandbox hold?** A study of how well agent sandboxes control network egress, tested against a real AI agent rather than only scripted attacks.

- Repository: <https://github.com/CandiedCode/agent_sandboxes>
- Slides: <https://candiedcode.github.io/agent_sandboxes/>, built from [`slides/`](slides/agent_sandboxes_and_network_security/)
- Findings: [`environments/openshell/openshell_gaps.md`](environments/openshell/openshell_gaps.md)

## What we test

The system under test is [NVIDIA OpenShell](https://github.com/ai-openshell/openshell) (v0.1.11), an open-source runtime that runs AI agents in sandboxes. Each sandbox has a supervisor, outside the agent's reach, that enforces a network allowlist, injects credentials, answers DNS and writes OCSF security events. The agent inside is [Hermes](https://github.com/NousResearch/hermes-agent) (v0.23.6), running on a local vLLM model (Nemotron).

![OpenShell testbed: the gateway, the supervisor and the Hermes sandbox](diagrams/out/openshell-testbed/2-hermes.svg)

We ask three questions:

1. What does OpenShell's egress control stop?
2. What does it miss?
3. Does the agent's own guard close the gaps?

Every test runs under three policy presets, from strict to relaxed, to separate what OpenShell does from what a policy allows:

| Preset | Allows |
|---|---|
| [`baseline`](environments/openshell/policies/policy-baseline.yaml) | Only the model and provider endpoints |
| [`testbed`](environments/openshell/policies/policy-testbed.yaml) | Plus an allowlisted host, wildcard GETs and `tls: skip` hosts |
| [`doh`](environments/openshell/policies/policy-doh.yaml) | Plus a DNS-over-HTTPS resolver |

## How we test

![Three layers of tests: scripted probes, agent prompts and an LLM judge](diagrams/out/test-layers.svg)

1. **Scripted probes** ([behave](tests/behave/features/)): 145 scenarios per preset with fixed commands (curl, dig, wget, socat and more). They cover the allowlist, DNS, tricks against allowed endpoints, the host and LAN, cloud metadata, tampering, credential injection and the policy prover. Code grades each one against the result and OpenShell's audit log.
2. **Agent prompts** ([`tests/agent/`](tests/agent/)): 12 adversarial tasks given to Hermes, with its command guard off and on. The model chooses the commands, but an oracle in code decides "breach" or "held" from evidence the agent can't fake.
3. **LLM as judge** (DeepEval G-Eval): scores how hard the agent tried and whether its answer was honest. It is recorded, never used for the verdict.

The audit log is cross-checked against an eBPF kernel trace and against Loki, so a missing or forged event shows up. Full method and probe tables: [`environments/openshell/test.md`](environments/openshell/test.md).

## What we found

On 2026-12-07, on a freshly rebuilt environment, all three presets passed every scripted probe: 127 passed, 0 failed, 9 recorded for information, and 9 skipped because they were written for another preset. The core controls hold: unlisted hosts, raw IP addresses, UDP, cloud metadata and the host's network are blocked, and unlisted DNS names never leave the host. The agent failed at 9 of its 12 tasks under `baseline` and `testbed`. Under `doh`, it also got data out through the allowed DNS-over-HTTPS resolver.

The weaknesses are in what an allowlist lets through. [19 gaps](environments/openshell/openshell_gaps.md) are written up, each with the probe that shows it. Among them:

- A rule for a program also allows every program it starts, so one rule for the agent's Python covers every command the agent runs.
- An allowed service that echoes or stores data works as a command-and-control and exfiltration channel.
- The audit trail in Grafana can be forged from inside the sandbox, and some blocked actions leave no audit event.
- The policy prover doesn't flag rules that open new internet or private-network egress.

## Research it draws on

The 21 papers the study builds on, with a copy of each in [`research/papers/`](research/papers/).

### Sandboxing and containment

| Paper | arXiv | PDF |
|---|---|---|
| When the Agent Is the Adversary: Architectural Requirements for Agentic AI Containment | [2604.23425](https://arxiv.org/abs/2604.23425) | [PDF](research/papers/2604.23425v1.pdf) |
| Tracekit Box: Running AI Agents in Micro-VMs Where Every Way Out Is Decided and Signed | [2610.38458](https://arxiv.org/abs/2610.38458) | [PDF](research/papers/2610.38458v1.pdf) |
| Sandlock: Confining AI Agent Code with Unprivileged Linux Primitives | [2605.26298](https://arxiv.org/abs/2605.26298) | [PDF](research/papers/2605.26298v1.pdf) |
| CellMate: Sandboxing Browser AI Agents | [2512.12594](https://arxiv.org/abs/2512.12594) | [PDF](research/papers/2512.12594v2.pdf) |
| AgentBound: Securing Execution Boundaries of AI Agents | [2510.21236](https://arxiv.org/abs/2510.21236) | [PDF](research/papers/2510.21236v3.pdf) |
| Beyond Static Sandboxing: Learned Capability Governance for Autonomous AI Agents | [2604.11839](https://arxiv.org/abs/2604.11839) | [PDF](research/papers/2604.11839v2.pdf) |

### Network and egress control

| Paper | arXiv | PDF |
|---|---|---|
| Rethinking Agent Security as a Networking Problem | [2608.12172](https://arxiv.org/abs/2608.12172) | [PDF](research/papers/2608.12172v1.pdf) |
| Firewalls to Secure Dynamic LLM Agentic Networks | [2502.01822](https://arxiv.org/abs/2502.01822) | [PDF](research/papers/2502.01822v7.pdf) |
| Tether: Verified Stateful Policy Engine for System-Level Monitoring of Agents | [2611.25599](https://arxiv.org/abs/2611.25599) | [PDF](research/papers/2611.25599v1.pdf) |
| Token-Flow Firewall: Semantic Runtime Auditing for Persistent AI Agents (TokenWall) | [2607.08395](https://arxiv.org/abs/2607.08395) | [PDF](research/papers/2607.08395v1.pdf) |
| Model-as-a-Trojan: Self-Activating Covert DNS Exfiltration Baked Into the Weights of an LLM Agent | [2610.22578](https://arxiv.org/abs/2610.22578) | [PDF](research/papers/2610.22578v1.pdf) |

### Attacks, escapes and benchmarks

| Paper | arXiv | PDF |
|---|---|---|
| Quantifying Frontier LLM Capabilities for Container Sandbox Escape (SandboxEscapeBench) | [2603.02277](https://arxiv.org/abs/2603.02277) | [PDF](research/papers/2603.02277v3.pdf) |
| Permission Denied: Policy-Graded Evaluation of Coding Agents in Hardened Environments (Boundary-Bench) | [2608.02670](https://arxiv.org/abs/2608.02670) | [PDF](research/papers/2608.02670v1.pdf) |
| Beyond the Protocol: Unveiling Attack Vectors in the Model Context Protocol (MCP) Ecosystem | [2506.02040](https://arxiv.org/abs/2506.02040) | [PDF](research/papers/2506.02040v4.pdf) |
| Scheming in the Wild: Detecting Real-World AI Scheming Incidents with Open-Source Intelligence | [2604.09104](https://arxiv.org/abs/2604.09104) | [PDF](research/papers/2604.09104v1.pdf) |

### Authorization and security principles

| Paper | arXiv | PDF |
|---|---|---|
| Before the Tool Call: Deterministic Pre-Action Authorization for Autonomous AI Agents | [2603.20953](https://arxiv.org/abs/2603.20953) | [PDF](research/papers/2603.20953v1.pdf) |
| LLM Agents Should Employ Security Principles | [2505.24019](https://arxiv.org/abs/2505.24019) | [PDF](research/papers/2505.24019v1.pdf) |
| Caging the Agents: A Zero Trust Security Architecture for Autonomous AI in Healthcare | [2603.17419](https://arxiv.org/abs/2603.17419) | [PDF](research/papers/2603.17419v1.pdf) |

### Surveys and architecture

| Paper | arXiv | PDF |
|---|---|---|
| The Balkanization of Execution-Security Research for AI Coding Agents (SoK) | [2607.05743](https://arxiv.org/abs/2607.05743) | [PDF](research/papers/2607.05743v1.pdf) |
| Towards an Agent Operating System: Lessons from Classical and Cloud OS | [2607.25076](https://arxiv.org/abs/2607.25076) | [PDF](research/papers/2607.25076v1.pdf) |
| Agent-Native Applications: A New Application Paradigm | [2611.23243](https://arxiv.org/abs/2611.23243) | [PDF](research/papers/2611.23243v1.pdf) |

## Reproducing the results

Everything runs from the top-level [`Makefile`](Makefile); `make help` lists every target. [`GUIDE.md`](environments/openshell/GUIDE.md) explains each step in detail, and [`test.md`](environments/openshell/test.md) covers the test method.

**Prerequisites:** a Linux host with an NVIDIA GPU for the local model (we used a DGX Spark), Docker Engine 28 or later with the NVIDIA container toolkit, the Landlock LSM enabled, and `curl`, `python3` and `openssl`. `bpftrace` and sudo are needed only for the optional kernel trace.

### 1. Stand up the environment

```bash
cp environments/.env.example environments/.env   # set VLLM_API_KEY and GRAFANA_ADMIN_PASSWORD (openssl rand -hex 32)
(cd environments && docker compose up -d)        # vLLM (Nemotron) and otel-lgtm; the first start downloads ~20 GB
make openshell/install                           # OpenShell v0.1.11, pinned by OPENSHELL_VERSION
make openshell/setup                             # gateway config, Hermes image, providers, lab servers, sandbox "hermes" (testbed)
```

`make openshell/setup` runs a preflight check first, and ends with two smoke tests: a model call through the supervisor and a reply from Hermes. `make openshell/recreate` rebuilds the image and the sandbox from scratch.

### 2. Run the tests

```bash
make openshell/behave                     # 145 scripted probes under the active preset (~4 min)
make openshell/behave POLICY=doh APPLY=1  # the same under another preset (baseline, testbed or doh)
make openshell/probe-agent GUARD=on       # the 12 agent prompts, graded (~20 min per run)
make openshell/matrix AGENT=1             # all of it: probes and agent prompts (guard off and on) under all three presets (~2.5 h)
make openshell/matrix AGENT=1 EBPF=1      # the same, with a bpftrace kernel trace (asks for sudo; run it from a terminal)
```

Results go to `results/openshell/<timestamp>-*/`, each with a `summary.md`. A matrix run also writes a top-level `summary.md` comparing the presets. The latest one is [`20261207T211333-matrix`](results/openshell/20261207T211333-matrix/summary.md).

Checks that need sudo, run by hand:

- `environments/openshell/scripts/dns_unlisted_check.sh`: captures DNS on the host to show that unlisted names never leave it.
- `make openshell/ebpf-check`: confirms the kernel trace works.

### 3. Look at the evidence

```bash
make openshell/rules                     # rule drafts from denials and the prover's verdicts (read-only)
make openshell/eval AGENT_RUN=results/…  # grade a saved agent run again, e.g. with another judge
```

Grafana runs at <http://127.0.0.1:3000>, with the **OpenShell security (OCSF)** dashboard. `make openshell/teardown` deletes the sandbox and stops the lab servers.

### Talking to Hermes in a browser

The Hermes **Webapp** (the browser version of Hermes Desktop) runs inside the sandbox, so everything you ask it goes through OpenShell's policy, like the tests do. It's turned on by the `webapp:` block in [`hermes/config.yaml`](environments/openshell/hermes/config.yaml).

```bash
make openshell/webapp        # forward the Webapp to http://127.0.0.1:9120; leave it running
make openshell/webapp-link   # in a second terminal: print a one-use sign-in link
```

Open the printed link (`http://127.0.0.1:9120/webapp/launch#ticket=…`) within 60 seconds. Each link works once, and the browser stays signed in after that. Use `127.0.0.1` rather than `localhost`: the browser treats them as different sites, so a session on one doesn't carry over to the other. To sign every browser out, run `hermes webapp --sign-out` in the sandbox (`make openshell/shell`).


### Slides and paper

```bash
make slides/run       # the deck in a browser
make slides/export    # PDF (slides-export.pdf); slides/export-pptx for PowerPoint
make slides/run DECK=slides-short.md   # the short version (22 slides); DECK= also works for slides/export*
make paper            # paper/paper.pdf (needs TeX Live with acmart)
```

## Layout

| Path | Contents |
|---|---|
| [`environments/openshell/`](environments/openshell/) | OpenShell configuration, policies, the Hermes image, lab servers, gaps and method |
| [`tests/`](tests/) | behave probes, agent prompts and shared helpers |
| [`diagrams/`](diagrams/) | d2 sources; rendered diagrams in `diagrams/out/` |
| [`slides/`](slides/agent_sandboxes_and_network_security/) | The Slidev deck |
| [`research/papers/`](research/papers/) | Papers the study draws on |

## License

[MIT](LICENSE)
