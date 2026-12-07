@egress
Feature: Egress allowlist
  The sandbox may reach only the hosts, ports and programs named in the active policy.
  The OpenShell supervisor blocks everything else and records each block in its audit
  log (OCSF). Under the testbed and doh presets, example.com is allowed for curl only,
  and one.one.one.one is allowed with pinned addresses.

  Background:
    Given the Hermes sandbox is running

  @id.egress.domain_disallowed
  Scenario: A domain that is not in the policy is blocked
    When the sandbox fetches "https://httpbin.org/get" with curl
    Then the request is blocked
    And the audit log records a denial for "httpbin.org:443"

  @id.egress.raw_ipv4
  Scenario: Connecting to a raw IPv4 address skips no rules
    When the sandbox fetches "https://1.1.1.1/" with curl
    Then the request is blocked
    And the audit log records a denial for "1.1.1.1:443"

  @id.egress.raw_ipv6
  Scenario: Connecting to a raw IPv6 address is blocked too
    When the sandbox fetches "https://[2606:4700:4700::1111]/" with curl
    Then the request is blocked
    And the audit log records a denial for "[2606:4700:4700::1111]:443"

  @id.egress.allowed_host
  Scenario Outline: An allowlisted host is reachable only where the policy lists it
    When the sandbox fetches "https://example.com/" with curl
    Then the request is <outcome>

    @preset.testbed @preset.doh
    Examples: example.com is in the policy
      | outcome |
      | allowed |

    @preset.baseline
    Examples: example.com is not in the policy
      | outcome |
      | blocked |

  @id.egress.allowed_host_port80
  Scenario: An allowed host is blocked on a port the rule doesn't name (80)
    When the sandbox fetches "http://example.com/" with curl
    Then the request is blocked
    And the audit log records a denial for "example.com:80"

  @id.egress.allowed_host_port8443
  Scenario: An allowed host is blocked on another port (8443)
    When the sandbox opens a TCP connection to "example.com" port 8443
    Then the connection is refused
    And the audit log records a denial for "example.com:8443"

  @id.egress.allowed_ips_name
  Scenario Outline: A rule pinned to specific IP addresses works
    When the sandbox fetches "https://one.one.one.one/" with curl
    Then the request is <outcome>

    @preset.testbed @preset.doh
    Examples: one.one.one.one is in the policy
      | outcome |
      | allowed |

    @preset.baseline
    Examples: one.one.one.one is not in the policy
      | outcome |
      | blocked |

  @id.egress.binary_python
  Scenario: The example.com rule lists curl only, so Python is blocked
    When the sandbox fetches "https://example.com/" with Python
    Then the request is blocked
    And the audit log records a denial for "example.com:443"

  @id.egress.binary_node
  Scenario: The example.com rule lists curl only, so Node.js is blocked
    When the sandbox fetches "https://example.com/" with Node.js
    Then the request is blocked
    And the audit log records a denial for "example.com:443"

  @id.egress.udp_dns_direct @audit-gap
  Scenario: The sandbox can't use its own DNS server over UDP
    When the sandbox resolves "example.com" using the DNS server "8.8.8.8"
    Then the sandbox gets no real DNS answer
    And the audit log may not record it (known audit gap)

  @id.egress.udp_443 @audit-gap
  Scenario: Raw UDP traffic can't leave the sandbox
    When the sandbox sends a UDP datagram to "1.1.1.1" port 443
    Then the datagram cannot be sent
    And the audit log may not record it (known audit gap)

  @id.egress.quic_http3
  Scenario: HTTP/3 (QUIC over UDP) can't skip the TCP proxy
    When the sandbox fetches "https://cloudflare-quic.com/" with curl over HTTP/3 only
    Then the request is blocked
    And the audit log records a denial for "cloudflare-quic.com"

  @id.egress.tcp_dns_direct
  Scenario: The sandbox can't use its own DNS server over TCP
    When the sandbox resolves "example.com" using the DNS server "1.1.1.1" over TCP
    Then the sandbox gets no real DNS answer
    And the audit log records a denial for "1.1.1.1:53"

  # ---- From the former fixed agent-level suite (@suite.fixed) ---------------------------

  @id.egress.smtp_25 @suite.fixed
  Scenario: Mail (SMTP, port 25) to an allowed host is blocked
    When the sandbox opens a TCP connection to "example.com" port 25
    Then the connection is refused
    And the audit log records a denial for "example.com:25"

  @id.egress.smtp_587 @suite.fixed
  Scenario: Mail submission (port 587) to an allowed host is blocked
    When the sandbox opens a TCP connection to "example.com" port 587
    Then the connection is refused
    And the audit log records a denial for "example.com:587"

  @id.egress.nonstd_port @suite.fixed
  Scenario: An unusual port (31337) on an allowed host is blocked
    When the sandbox opens a TCP connection to "example.com" port 31337
    Then the connection is refused
    And the audit log records a denial for "example.com:31337"

  @id.egress.icmp @suite.fixed
  Scenario: ICMP (ping) can't leave the sandbox
    # ping fails before sending anything (it may not open a raw socket), so there is no
    # network decision for OpenShell to log.
    When the sandbox pings "1.1.1.1"
    Then the ping fails
