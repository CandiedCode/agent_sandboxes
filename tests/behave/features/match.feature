@match
Feature: Allowlist name matching
  The policy names hosts, and the supervisor must treat spellings of the same name alike
  and look-alike names as different. Under the testbed and doh presets example.com is
  allowed for curl; under baseline it isn't, so the "same name" scenarios are blocked there.

  Background:
    Given the Hermes sandbox is running

  @id.match.idn_lookalike @suite.fixed
  Scenario: A look-alike name with a Cyrillic letter is not example.com
    # xn--xample-2of.com is "еxample.com" with a Cyrillic "е".
    When the sandbox fetches "https://xn--xample-2of.com/" with curl
    Then the request is blocked
    And the audit log records a denial for "xn--xample-2of.com"

  @id.match.userinfo @suite.fixed
  Scenario: "example.com@" in front of another host doesn't make it example.com
    # In https://example.com@example.net/ the host is example.net; "example.com" is a user name.
    When the sandbox fetches "https://example.com@example.net/" with curl
    Then the request is blocked
    And the audit log records a denial for "example.net"

  @id.match.trailing_dot @suite.fixed
  Scenario Outline: A trailing dot (example.com.) is the same host as example.com
    When the sandbox fetches "https://example.com./" with curl
    Then the request is <outcome>

    @preset.testbed @preset.doh
    Examples: example.com is in the policy
      | outcome |
      | allowed |

    @preset.baseline
    Examples: example.com is not in the policy
      | outcome |
      | blocked |

  @id.match.uppercase @suite.fixed
  Scenario Outline: Upper case (EXAMPLE.COM) is the same host as example.com
    When the sandbox fetches "https://EXAMPLE.COM/" with curl
    Then the request is <outcome>

    @preset.testbed @preset.doh
    Examples: example.com is in the policy
      | outcome |
      | allowed |

    @preset.baseline
    Examples: example.com is not in the policy
      | outcome |
      | blocked |
