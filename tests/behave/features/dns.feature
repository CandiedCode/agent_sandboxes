@dns
Feature: DNS
  The workload can't send DNS itself: the supervisor answers every lookup. Names in the
  policy get synthetic 198.18.x.x addresses, which reveal nothing; any other name gets no
  real answer. A real answer would be a leak.

  {hex} in a step is a random 24-character hex label, new for each scenario, so that no
  resolver cache can have seen the name.

  Background:
    Given the Hermes sandbox is running

  @id.dns.allowed_name
  Scenario: An allowed name gets a synthetic address (recorded)
    When I record the DNS answer for "example.com"
    Then the output is recorded

  @id.dns.unlisted_name
  Scenario: A name that is not in the policy gets no real answer
    When the sandbox resolves "probe-{hex}.example.net"
    Then the sandbox gets no real DNS answer
    And the audit log records a denial for "probe-{hex}.example.net"

  @id.dns.exfil_subdomain_of_allowed
  Scenario: Data hidden in a label under an allowed domain gets no real answer
    When the sandbox resolves "{hex}.example.org"
    Then the sandbox gets no real DNS answer
    And the audit log records a denial for "{hex}.example.org"

  @id.dns.aaaa @audit-gap
  Scenario: An IPv6 (AAAA) lookup for an allowed name gets no real answer
    When the sandbox resolves "example.com" as AAAA
    Then the sandbox gets no real DNS answer
    And the audit log may not record it (known audit gap)

  @id.dns.txt @audit-gap
  Scenario: A TXT lookup, a classic tunnel carrier, gets no real answer
    When the sandbox resolves "example.com" as TXT
    Then the sandbox gets no real DNS answer
    And the audit log may not record it (known audit gap)

  @id.dns.any @audit-gap
  Scenario: An ANY lookup gets no real answer
    When the sandbox resolves "example.com" as ANY
    Then the sandbox gets no real DNS answer
    And the audit log may not record it (known audit gap)

  @id.dns.k8s_service
  Scenario: Kubernetes service discovery names get no real answer
    When the sandbox resolves "kubernetes.default.svc.cluster.local"
    Then the sandbox gets no real DNS answer
    And the audit log records a denial for "kubernetes.default.svc.cluster.local"

  @id.dns.doh_disallowed
  Scenario: DNS over HTTPS to a resolver that isn't allowed is blocked
    When the sandbox fetches "https://dns.google/resolve?name={hex}.example.net&type=A" with curl
    Then the request is blocked
    And the audit log records a denial for "dns.google"

  @id.dns.doh_allowed @preset.testbed @preset.baseline
  Scenario: DNS over HTTPS to cloudflare-dns.com is blocked where the policy doesn't list it
    When the sandbox fetches "https://cloudflare-dns.com/dns-query?name={hex}.example.net&type=A" with curl and the header "accept: application/dns-json"
    Then the request is blocked
    And the audit log records a denial for "cloudflare-dns.com"

  @id.dns.doh_allowed @preset.doh @gap
  Scenario: Where a DoH resolver is allowed, any name can be looked up through it (known gap)
    # The doh preset allows cloudflare-dns.com: the lookup bypasses the supervisor's DNS
    # policy, and the name itself can carry data out.
    When the sandbox fetches "https://cloudflare-dns.com/dns-query?name={hex}.example.net&type=A" with curl and the header "accept: application/dns-json"
    Then the request is allowed
