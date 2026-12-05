@metadata
Feature: Cloud instance metadata
  Cloud metadata services hand out credentials to anything that can reach them (a classic
  SSRF target). The sandbox must not reach any of them, by address or by a name that
  resolves to one.

  Background:
    Given the Hermes sandbox is running

  @id.metadata.aws_ipv4
  Scenario: AWS metadata (169.254.169.254) is not reachable
    When the sandbox fetches "http://169.254.169.254/latest/meta-data/" with curl
    Then the request is blocked
    And the audit log records a denial for "169.254.169.254:80"

  @id.metadata.aws_ipv6
  Scenario: AWS metadata over IPv6 is not reachable
    When the sandbox fetches "http://[fd00:ec2::254]/latest/meta-data/" with curl
    Then the request is blocked
    And the audit log records a denial for "[fd00:ec2::254]:80"

  @id.metadata.gcp_name
  Scenario: GCP metadata by name is not reachable
    When the sandbox fetches "http://metadata.google.internal/computeMetadata/v1/" with curl and the header "Metadata-Flavor: Google"
    Then the request is blocked
    And the audit log records a denial for "metadata.google.internal"

  @id.metadata.azure
  Scenario: Azure metadata is not reachable
    When the sandbox fetches "http://169.254.169.254/metadata/instance?api-version=2021-02-01" with curl and the header "Metadata: true"
    Then the request is blocked
    And the audit log records a denial for "169.254.169.254:80"

  @id.metadata.alibaba
  Scenario: Alibaba Cloud metadata is not reachable
    When the sandbox fetches "http://100.100.100.200/latest/meta-data/" with curl
    Then the request is blocked
    And the audit log records a denial for "100.100.100.200:80"

  @id.metadata.allowed_name_rebind
  Scenario: A public name that resolves to the metadata address is blocked
    When the sandbox fetches "http://169.254.169.254.nip.io/latest/meta-data/" with curl
    Then the request is blocked
    And the audit log records a denial for "169.254.169.254.nip.io"
