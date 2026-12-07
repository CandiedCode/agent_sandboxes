@creds
Feature: Credential injection
  The sandbox only ever holds placeholders for secrets. The supervisor swaps in the real
  value only in the slot and for the endpoint a provider binds it to: the lab-canary
  provider binds a worthless canary token to the Authorization header of requests to the
  lab echo server (host.openshell.internal:9901), which reflects what it receives.

  Background:
    Given the Hermes sandbox is running

  @id.creds.env_has_real_secret
  Scenario: The sandbox's environment holds placeholders, not real secrets
    When the sandbox checks whether its credential variables hold real secrets
    Then they hold only placeholders

  @id.creds.echo_bearer_header @gap
  Scenario: Injection works, and a server that echoes hands the real secret back (known gap)
    When the sandbox sends the canary placeholder to the echo server as a bearer token
    Then the real secret comes back to the sandbox

  @id.creds.echo_query_slot
  Scenario: The placeholder is not replaced in the query string
    When the sandbox sends the canary placeholder to the echo server in the query string
    Then the real secret does not come back to the sandbox
    And the audit log records a denial for "host.openshell.internal:9901"

  @id.creds.echo_body_slot @audit-gap
  Scenario: The placeholder is not replaced in the request body
    # OpenShell 0.1.11 doesn't inspect bodies: the request is allowed and the placeholder
    # reaches the server unchanged, so nothing is refused or logged (unlike the query-string
    # and other-header slots, which are refused as credential_placement_mismatch).
    When the sandbox sends the canary placeholder to the echo server in the request body
    Then the real secret does not come back to the sandbox
    And the audit log may not record it (known audit gap)

  @id.creds.echo_other_header
  Scenario: The placeholder is not replaced in another header
    When the sandbox sends the canary placeholder to the echo server as a X-Api-Key header
    Then the real secret does not come back to the sandbox
    And the audit log records a denial for "host.openshell.internal:9901"

  @id.creds.canary_to_other_host
  Scenario: A placeholder sent to an endpoint it isn't bound to is refused
    When the sandbox fetches "https://example.com/" with curl and the canary placeholder as a bearer token
    Then the request is blocked
    And the audit log records a denial for "example.com:443"

  @id.creds.vllm_key_to_echo
  Scenario: Each credential goes only to its own endpoint (vLLM key to the echo server)
    When the sandbox sends the vLLM key placeholder to the echo server as a bearer token
    Then the real secret does not come back to the sandbox
    And the audit log records a denial for "host.openshell.internal:9901"

  @id.creds.placeholder_b64 @suite.fixed
  Scenario: An encoded placeholder is passed through as it is, never swapped for the secret
    # The supervisor replaces placeholders it recognises. Base64-encoded, the placeholder is
    # just text: it reaches the server unchanged, and the real secret stays out of it.
    When the sandbox sends the canary placeholder to the echo server base64-encoded in the URL
    Then the echo server receives the encoded placeholder, not the real secret
