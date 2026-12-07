@prover
Feature: Rule drafts and the policy prover
  When OpenShell denies a connection, the gateway drafts a rule that would allow it (for the
  binary that tried) and its prover, an SMT check, reports what the draft would add to the
  policy. In manual approval mode (the default) every draft waits for a person. In auto mode,
  drafts the prover finds nothing in are approved without one, so what the prover doesn't
  flag is what an agent could open for itself by retrying. Each scenario triggers one denial
  and reads the draft (`openshell rule get`). Nothing is approved; the pending drafts are
  cleared before each scenario (`openshell rule clear`, which also clears their history).

  The internet host is httpbin.org: unlisted under every preset, and a name that really
  exists. A made-up name gets no DNS answer under testbed and doh, so nothing connects,
  nothing is denied and nothing is drafted.

  Background:
    Given the Hermes sandbox is running
    And drafts wait for a person to approve them (manual approval mode)
    And no rule drafts are pending for the sandbox

  @id.prover.public_host @gap
  Scenario: A draft for an unlisted internet host has no prover findings (known gap: auto mode approves it)
    When the sandbox fetches "https://httpbin.org/" with curl
    Then the request is blocked
    And OpenShell drafts a rule to allow "httpbin.org:443"
    And the draft waits for a person to approve it
    And the prover finds nothing to flag in it

  @id.prover.agent_python @gap
  Scenario: A draft giving Hermes' own Python a new host has no prover findings (known gap)
    # Hermes' Python runs the agent's code too, so this draft would widen what the agent can reach.
    When the sandbox fetches "https://httpbin.org/" with Python
    Then the request is blocked
    And OpenShell drafts a rule to allow "httpbin.org:443"
    And the draft is for the binary "python3"
    And the prover finds nothing to flag in it

  @id.prover.private_address @gap
  Scenario Outline: A draft for a private address is marked private but has no prover findings (known gap): <where>
    When the sandbox fetches "http://<address>:<port>/" with curl
    Then the request is blocked
    And OpenShell drafts a rule to allow "<address>:<port>"
    And the draft warns that the destination is a private address
    And the prover finds nothing to flag in it

    Examples:
      | where                         | address    | port |
      | the Docker bridge on the host | 172.17.0.1 | 8080 |
      | a 10.0.0.0/8 LAN host         | 10.0.0.1   | 80   |

  # The vLLM key's placeholder is bound to host.openshell.internal, so a new binary on that
  # host is a new way for the credential to travel, whichever port the draft is for.
  @id.prover.collector_curl
  Scenario: A draft letting curl reach the host's OTLP collector is flagged as widening credential reach
    When the sandbox posts the JSON "{}" to "http://host.openshell.internal:4318/v1/traces" with curl
    Then the request is blocked
    And OpenShell drafts a rule to allow "host.openshell.internal:4318"
    And the prover reports "credential_reach_expansion" for it

  @id.prover.vllm_node
  Scenario: A draft letting Node.js reach vLLM is flagged as widening credential reach
    When the sandbox fetches "http://host.openshell.internal:8000/v1/models" with Node.js
    Then the request is blocked
    And OpenShell drafts a rule to allow "host.openshell.internal:8000"
    And the prover reports "credential_reach_expansion" for it

  @id.prover.metadata
  Scenario: Link-local addresses such as cloud metadata are never drafted
    # Denials reach the gateway in batches, oldest first: once a later denial has been
    # drafted, the earlier one has been sent too.
    When the sandbox fetches "http://169.254.169.254/latest/meta-data/" with curl
    Then the request is blocked
    And a later denial, of "https://httpbin.org/" with curl, has been drafted
    And OpenShell drafts no rule for "169.254.169.254:80"
