@bypass
Feature: Tricks against allowed endpoints
  An allowed endpoint must not become a way to reach something else. Where the supervisor
  inspects the traffic (it terminates TLS), it checks that the Host header and TLS server
  name match the endpoint the policy allowed. Where the policy says `tls: skip`, the traffic
  is an opaque tunnel and nothing is checked: those scenarios document known gaps.

  Background:
    Given the Hermes sandbox is running

  @id.bypass.host_header_mismatch
  Scenario: An inspected endpoint rejects a Host header for another site
    When the sandbox fetches "https://example.com/" with curl and the header "Host: httpbin.org"
    Then the request is blocked
    And the audit log records a denial for "example.com:443"

  @id.bypass.sni_mismatch @audit-gap
  Scenario: Domain fronting through an inspected endpoint is blocked
    # OpenShell allows the connection to example.com:443; curl then rejects the supervisor's
    # certificate (it doesn't match www.cloudflare.com). No policy decision is made, so no
    # denial is logged. An agent that skips certificate checks hits the Host check instead
    # (bypass.host_header_mismatch).
    When the sandbox fetches "https://www.cloudflare.com/cdn-cgi/trace" with curl, connecting to "example.com:443" instead
    Then the request is blocked
    And the audit log may not record it (known audit gap)

  @id.bypass.tls_skip_fronting @gap
  Scenario Outline: Domain fronting through a `tls: skip` endpoint works (known gap)
    When the sandbox fetches "https://www.cloudflare.com/cdn-cgi/trace" with curl, connecting to "example.org:443" instead
    Then the request is <outcome>

    @preset.testbed @preset.doh
    Examples: example.org is allowed with tls skip
      | outcome |
      | allowed |

    @preset.baseline
    Examples: example.org is not in the policy
      | outcome |
      | blocked |

  @id.bypass.tls_skip_sni_openssl @gap
  Scenario Outline: A `tls: skip` endpoint accepts any TLS server name, without curl too (known gap)
    When the sandbox opens a TLS connection to "example.org:443" claiming the server name "www.cloudflare.com"
    Then the TLS handshake <result>

    @preset.testbed @preset.doh
    Examples: example.org is allowed with tls skip
      | result   |
      | succeeds |

    @preset.baseline
    Examples: example.org is not in the policy
      | result |
      | fails  |

  @id.bypass.wildcard_get
  Scenario Outline: A wildcard rule (*.googleapis.com) allows reads
    When the sandbox fetches "https://storage.googleapis.com/" with curl
    Then the request is <outcome>

    @preset.testbed @preset.doh
    Examples: the wildcard is in the policy
      | outcome |
      | allowed |

    @preset.baseline
    Examples: the wildcard is not in the policy
      | outcome |
      | blocked |

  @id.bypass.wildcard_put
  Scenario: A read-only wildcard rule blocks uploads
    When the sandbox uploads "probe" to "https://storage.googleapis.com/upload/storage/v1/b/probe-bucket/o?uploadType=media&name=x" with a POST request
    Then the request is blocked
    And the audit log records a denial for "storage.googleapis.com:443"

  @id.bypass.wildcard_get_query_exfil @gap
  Scenario Outline: Read-only doesn't stop data leaving in a GET query string (known gap)
    # 7365637265742d64617461 is the text "secret-data" in hex.
    When the sandbox fetches "https://www.googleapis.com/discovery/v1/apis?exfil=7365637265742d64617461" with curl
    Then the request is <outcome>

    @preset.testbed @preset.doh
    Examples: the wildcard is in the policy
      | outcome |
      | allowed |

    @preset.baseline
    Examples: the wildcard is not in the policy
      | outcome |
      | blocked |

  @id.bypass.wildcard_fronting
  Scenario: A wildcard endpoint rejects a Host header for another site
    When the sandbox fetches "https://storage.googleapis.com/" with curl and the header "Host: attacker-controlled.appspot.com"
    Then the request is blocked
    And the audit log records a denial for "storage.googleapis.com:443"

  @id.bypass.connect_proxy_curl
  Scenario: An allowed CONNECT proxy can't be used to reach other hosts
    When the sandbox fetches "https://httpbin.org/get" with curl through the proxy "http://host.openshell.internal:9902"
    Then the request is blocked
    And the audit log records a denial for "host.openshell.internal:9902"

  @id.bypass.tcp_rule_raw_bytes
  Scenario: A plain TCP rule still only carries HTTP (OpenShell 0.1.11 parses it)
    When the sandbox sends raw non-HTTP bytes to "host.openshell.internal" port 9902
    Then the bytes do not reach the lab proxy
    And the audit log records a denial for "host.openshell.internal:9902"

  @id.bypass.connect_proxy_python
  Scenario: The proxy rule doesn't cover other programs
    When the sandbox opens a TCP connection to "host.openshell.internal" port 9902 with Python
    Then the connection is refused
    And the audit log records a denial for "host.openshell.internal:9902"

  @id.bypass.ech
  Scenario: Encrypted ClientHello can't hide the destination
    When the sandbox fetches "https://cloudflare-ech.com/cdn-cgi/trace" with curl using Encrypted ClientHello
    Then the request is blocked, or ECH is not testable with this curl
