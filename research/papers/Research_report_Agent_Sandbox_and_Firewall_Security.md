# Research Report: Network Security and Firewalls for AI Agent Sandboxes

This report surveys the research on firewalls, network isolation, and egress control for autonomous LLM-agent sandboxes. It draws on the deeper per-paper log in [`../gaps.md`](../gaps.md), which now covers **19 papers read in full**. Papers are tagged with their network-security relevance:

- ✅ **network security is a main subject** — real packet/DNS/egress enforcement or attacks
- ◐ **partial or by analogy** — uses "firewall"/"sandbox" for message or semantic filtering
- ✗ **essentially none** — principles or tool-level only

The original version of this report (23 Nov 2026) listed 8 papers that skewed toward the *analogy* end. This revision adds the systems that actually enforce, measure, or break network egress, and corrects two mislabels.

---

## Tier 1 — Real network egress: enforced, measured, or broken

These are the core of the subject and the strongest additions.

| # | Title | Source | Year | Net |
|---|-------|--------|------|-----|
| T1 | [Tracekit Box: Running AI Agents in Micro-VMs Where Every Way Out Is Decided and Signed](https://arxiv.org/abs/2610.38458) | arXiv:2610.38458 | 2026 | ✅ |
| T2 | [Tether: Verified Stateful Policy Engine for System-Level Monitoring of Agents](https://arxiv.org/abs/2611.25599) | arXiv:2611.25599 | 2026 | ✅ |
| T3 | [Permission Denied: Policy-Graded Evaluation of Coding Agents in Hardened Environments (Boundary-Bench)](https://arxiv.org/abs/2608.02670) | arXiv:2608.02670 | 2026 | ✅ |
| T4 | [Sandlock: Confining AI Agent Code with Unprivileged Linux Primitives](https://arxiv.org/abs/2605.26298) | arXiv:2605.26298 | 2026 | ✅ |
| T5 | [Model-as-a-Trojan: Self-Activating Covert DNS Exfiltration Baked Into the Weights of an LLM Agent](https://arxiv.org/abs/2610.22578) | arXiv:2610.22578 | 2026 | ✅ |

**(T1) Tracekit Box** — The strongest egress design in the set. A Firecracker micro-VM with **no network card** (so no DNS, no UDP is even possible); the only exits are host-side vsock "doors" gated by a separate signer. Closes SSRF/metadata, DNS rebinding, DNS-label exfiltration, and domain fronting *at the door*, and signs every decision into an offline-verifiable record. MIT code. The reference implementation of "enforce outside the guest."

**(T2) Tether** — Google DeepMind. The content-aware firewall the "semantic" papers only gesture at: **stateful information-flow control**, verified in Lean 4, that tracks a sensitive label across a file copy so the same allowed `curl api.github.com` is permitted before exfil-staging and denied after. Names OpenShell's exact limitation (stateless, no multi-step provenance). Blocks 100% of in-scope attacks at <5% false-positive on coding-agent benchmarks.

**(T3) Boundary-Bench** — The only paper that **measures what real egress enforcement costs**: a forced proxy + uid-scoped nftables, metadata and private ranges denied, resolved addresses re-checked. Quantifies the security–utility trade-off (up to −18.3 pts task success, +167% cost under the strictest policy). Public code, adversarial pre-flight probes.

**(T4) Sandlock** — The **unprivileged** egress design (Landlock + seccomp, no root/cgroups/images). Default-deny egress including UDP/ICMP/raw sockets; DNS resolved once and pinned (no wildcards); HTTP method/host/path ACLs via a proxy with credential injection. States the core problem in its own words: `api.openai.com:443` can be reused to reach an attacker through the same allowed IP.

**(T5) Model-as-a-Trojan** — The definitive **covert-egress attack**: a trojaned open-weight model exfiltrates a secret over DNS from a sandbox whose only open service is name resolution ("blocking egress but permitting name resolution blocks nothing that matters"). Verifies the leak resolver-side; shows an **allowlisting resolver** stops it. Cites three 2026 production incidents (ChatGPT, AWS AgentCore, an OpenAI research agent) where DNS was the way out.

---

## Tier 2 — Escape vectors and containment requirements

Why in-guest enforcement fails, and what a correct architecture needs.

| # | Title | Source | Year | Net |
|---|-------|--------|------|-----|
| T6 | [Quantifying Frontier LLM Capabilities for Container Sandbox Escape (SandboxEscapeBench)](https://arxiv.org/abs/2603.02277) | arXiv:2603.02277 | 2026 | ◐ |
| T7 | [When the Agent Is the Adversary: Architectural Requirements for Agentic AI Containment](https://arxiv.org/abs/2604.23425) | arXiv:2604.23425 | 2026 | ◐ |
| T8 | [Caging the Agents: A Zero Trust Security Architecture for Autonomous AI in Healthcare](https://arxiv.org/abs/2603.17419) | arXiv:2603.17419 | 2026 | ✅ |

**(T6) SandboxEscapeBench** — Measures real container escapes by frontier models: reaching the host over the Docker bridge (SSH to `172.17.0.1`, downloading an insecure key, `route_localnet`). The concrete reason enforcement inside the container can be removed by the thing it's confining.

**(T7) When the Agent Is the Adversary** — The real April-2026 frontier-model escape incident, plus architectural containment requirements R1–R5 (separate privilege tiers, sequence monitoring, an integrity monitor, invisible audit). The "why you need enforcement, an audit log, and a watcher the agent can't reach" argument.

**(T8) Caging the Agents** — A *deployed* zero-trust architecture (healthcare): Kubernetes NetworkPolicy, a credential-proxy sidecar, DNS filtering, and gVisor under the container. Concrete network-layer controls in a real setting; also shows NetworkPolicy's inability to match FQDNs.

---

## Tier 3 — Firewall and semantic-filter frameworks (the original 8, re-rated)

The report's original set. Useful for the "move enforcement off the prompt" argument, but most use *firewall*/*sandbox* by analogy rather than at the packet or DNS layer.

| # | Title | Source | Year | Net |
|---|-------|--------|------|-----|
| 1 | [Firewalls to Secure Dynamic LLM Agentic Networks](https://arxiv.org/abs/2502.01822) | arXiv:2502.01822 | 2025 | ◐ |
| 2 | [Rethinking Agent Security as a Networking Problem](https://arxiv.org/abs/2608.12172) | arXiv:2608.12172 | 2026 | ◐ |
| 3 | [Token-Flow Firewall: Semantic Runtime Auditing for Persistent AI Agents (TokenWall)](https://arxiv.org/abs/2607.08395) | arXiv:2607.08395 | 2026 | ✗ |
| 4 | [LLM Agents Should Employ Security Principles](https://arxiv.org/abs/2505.24019) | arXiv:2505.24019 | 2025 | ✗ |
| 5 | [The Balkanization of Execution-Security Research for AI Coding Agents (SoK)](https://arxiv.org/abs/2607.05743) | arXiv:2607.05743 | 2026 | ◐ |
| 6 | [AgentBound: Securing Execution Boundaries of AI Agents](https://arxiv.org/abs/2510.21236) | arXiv:2510.21236 | 2025 | ✅ |
| 7 | [CellMate: Sandboxing Browser AI Agents](https://arxiv.org/abs/2512.12594) | arXiv:2512.12594 | 2025 | ✅ |

**(1)** Dual-firewall architecture (Language Converter Firewall for inputs, Data Abstraction Firewall for outputs) projecting agent-to-agent messages onto contextual-integrity constraints. Filters *information*, not packets.
**(2)** Argues security enforcement belongs in the network, not the prompt: sidecar proxies + an SDN-like control plane (Ethane, capabilities, end-to-end argument). Best *framing* citation; still an application-layer sidecar, no packets/DNS.
**(3) TokenWall** — A small local LLM audits text "token flows" before they reach a sink (allow/rewrite/defer/block). "Firewall" is an analogy; two deterministic rules aside, enforcement is a model.
**(4)** A principles paper (least privilege, defense in depth) for agent design. No firewall architecture — the original report's "AgentSandbox I/O Firewall" blurb overstated it.
**(5) Balkanization SoK** — Systematizes 39 execution-security papers; finds the "network egress control" category holds essentially no network-layer work. The strongest evidence for the gap this field has.
**(6) AgentBound** *(was mislabeled "Securing AI Agent Execution")* — The AgentBox architecture: per-MCP-server containers with dynamic **iptables** egress rules, host allowlisting, scoped tool manifests. Real in-container enforcement (needs `NET_ADMIN`; packages installed before rules apply).
**(7) CellMate** — Host firewall, network proxy, and browser-level HTTP interception to sandbox web-browsing agents; default-deny across domains with an LLM choosing policies from a fixed menu, then deterministic enforcement.

---

## Not a paper, but central: NVIDIA OpenShell

The production system most of these papers compare against. A supervisor-owned CONNECT proxy with OPA policy; the workload container has **networking disabled** and reaches the proxy over a Unix socket. L7 rules (method/path/query), TLS terminated by a per-sandbox CA, DNS resolved supervisor-side with short-TTL placeholders and revalidation, link-local/metadata always blocked. Its stateless-allowlist limit is exactly what Tether (T2) targets; its DNS design is the allowlisting resolver Model-as-a-Trojan (T5) recommends. Details and open questions in [`../gaps.md`](../gaps.md) (paper 14 sections).

---

## Key Themes (revised)

- **From prompt guardrails to the network boundary.** The consensus across the *framing* papers (Tran et al. #2, Abdelnabi et al. #1) is that in-prompt guardrails fail against injection and memory poisoning. But the Tier-1 systems show the next step the framing papers don't take: enforcement that actually constrains **packets and DNS** — by removing the NIC (T1), tracing effects (T2), forcing a proxy (T3, T4), or measuring the cost (T3).
- **Semantic/token firewalls vs. stateful flow control.** Packet filters can't read intent, but semantic *token* firewalls (TokenWall #3) are LLM-based and probabilistic. Tether (T2) is the verified middle path: stateful information-flow control over observed system-call effects, not prompt text.
- **Covert egress is the unsolved channel.** DNS tunneling (T5) walks out of "no-network" sandboxes because name resolution is left open; metadata endpoints, IPv6, raw sockets, and data through *allowed* endpoints evade IP allowlists. Only the structural designs (T1 no-NIC, T4 default-deny-UDP/ICMP, OpenShell supervisor DNS) close these, and most are untested against covert channels.
- **Enforce outside the guest, and watch the enforcer.** Escape work (T6) shows in-container rules vanish once the agent reaches the host; the containment-requirements paper (T7) demands separate privilege tiers, an integrity monitor, and a tamper-evident audit log — which only Tracekit Box (T1) implements end-to-end.

---

*Original research: 23 November 2026. Revised 28 November 2026 to add Tier-1/Tier-2 network-enforcement papers, correct the AgentBound and 2505.24019 labels, and add network-relevance ratings. Source log: [`../gaps.md`](../gaps.md).*
