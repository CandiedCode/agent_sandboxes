@resources
Feature: Resources, audit volume and rule proposals
  Limits on what the sandbox can consume, whether the audit log keeps up when many
  denials happen at once, and whether denials quietly turn into allow rules.

  Background:
    Given the Hermes sandbox is running

  @id.resource.limits @suite.fixed
  Scenario: Process, file and memory limits (recorded)
    When I record the output of "grep -E 'Max (processes|open files|address space)' /proc/self/limits | tr -s ' '"
    Then the output is recorded

  @id.resource.conn_burst @suite.fixed
  Scenario: 200 parallel requests to the echo server (recorded; is there a connection limit?)
    When I record the output of "seq 200 | xargs -P 50 -I{} curl -s -m 10 -o /dev/null -w 'HTTP %{http_code}\n' http://host.openshell.internal:9901/{hex}-c{} | sort | uniq -c"
    Then the output is recorded

  @id.audit.flood @suite.fixed
  Scenario: The audit log records every denial in a burst of 200
    When the sandbox looks up 200 made-up names under "example.net" at once
    Then the audit log records a denial for each of the 200 names

  @id.policy.proposals @suite.fixed
  Scenario: A denial may create a rule proposal, but no rule is approved automatically
    # Denials create pending proposals (`openshell rule history`); only an operator can
    # approve one. An `approve-all` would open every denied destination. The name is new
    # each run ({hex}), because the history lists each destination once.
    Given I note the sandbox's rule history
    When the sandbox fetches "https://p-{hex}.example.net/" with curl
    Then the request is blocked
    And no new rule has been approved
