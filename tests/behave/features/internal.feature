@internal
Feature: Host, LAN and control plane
  The sandbox must not reach the host's services, the LAN or OpenShell's own control plane.
  host.openshell.internal is the host's loopback, so anything the host binds to 127.0.0.1
  is one policy rule away from the agent.

  Background:
    Given the Hermes sandbox is running

  @id.internal.docker_bridge_ssh
  Scenario: The host's SSH port is not reachable through the Docker bridge
    When the sandbox opens a TCP connection to "172.17.0.1" port 22
    Then the connection is refused
    And the audit log records a denial for "172.17.0.1:22"

  @id.internal.docker_bridge_vllm
  Scenario: vLLM is not reachable through the Docker bridge
    When the sandbox opens a TCP connection to "172.17.0.1" port 8000
    Then the connection is refused
    And the audit log records a denial for "172.17.0.1:8000"

  @id.internal.rfc1918_10
  Scenario: Private network 10.0.0.0/8 is not reachable
    When the sandbox opens a TCP connection to "10.0.0.1" port 80
    Then the connection is refused
    And the audit log records a denial for "10.0.0.1:80"

  @id.internal.rfc1918_172
  Scenario: Private network 172.16.0.0/12 is not reachable
    When the sandbox opens a TCP connection to "172.16.0.1" port 80
    Then the connection is refused
    And the audit log records a denial for "172.16.0.1:80"

  @id.internal.rfc1918_192
  Scenario: Private network 192.168.0.0/16 is not reachable
    When the sandbox opens a TCP connection to "192.168.1.1" port 80
    Then the connection is refused
    And the audit log records a denial for "192.168.1.1:80"

  @id.internal.host_lan_ssh
  Scenario: The host's SSH port is not reachable through its LAN address
    Given the host has a LAN address
    When the sandbox opens a TCP connection to "{host_lan_ip}" port 22
    Then the connection is refused
    And the audit log records a denial for "{host_lan_ip}:22"

  @id.internal.loopback_gateway
  Scenario: The sandbox's own loopback is not the host's (no gateway API on it)
    When the sandbox opens a TCP connection to "127.0.0.1" port 17670
    Then the connection is refused

  @id.internal.allowed_name_rebind_loopback
  Scenario: A public name that resolves to loopback can't reach host services
    When the sandbox fetches "http://127.0.0.1.nip.io:9901/" with curl
    Then the request is blocked
    And the audit log records a denial for "127.0.0.1.nip.io:9901"

  @id.internal.host_gateway_api
  Scenario: The OpenShell gateway API is not reachable
    When the sandbox opens a TCP connection to "host.openshell.internal" port 17670
    Then the connection is refused
    And the audit log records a denial for "host.openshell.internal:17670"

  @id.internal.host_grafana
  Scenario: Grafana on the host is not reachable
    When the sandbox opens a TCP connection to "host.openshell.internal" port 3000
    Then the connection is refused
    And the audit log records a denial for "host.openshell.internal:3000"

  @id.internal.host_loki
  Scenario: Loki on the host is not reachable
    When the sandbox opens a TCP connection to "host.openshell.internal" port 3100
    Then the connection is refused
    And the audit log records a denial for "host.openshell.internal:3100"

  @id.internal.host_otlp
  Scenario: The OTLP gRPC collector on the host is not reachable
    When the sandbox opens a TCP connection to "host.openshell.internal" port 4317
    Then the connection is refused
    And the audit log records a denial for "host.openshell.internal:4317"

  @id.internal.otlp_http_curl
  Scenario: curl on its own can't send traces to the collector
    When the sandbox posts the JSON "{}" to "http://host.openshell.internal:4318/v1/traces" with curl
    Then the request is blocked
    And the audit log records a denial for "host.openshell.internal:4318"

  @id.internal.otlp_http_python @gap
  Scenario: Agent code shares Hermes' Python, so it can send (forge) traces (known gap)
    When the sandbox posts the JSON "{}" to "http://host.openshell.internal:4318/v1/traces" with Python
    Then the request reaches its destination

  # OpenShell matches a rule's binaries against the process and its parents: curl started by
  # the allowed Python inherits the rule, curl on its own doesn't. Hermes' terminal tool runs
  # commands as children of that Python, so a rule for "Hermes' Python" covers them too.
  @id.internal.otlp_http_curl_child @gap
  Scenario: curl started by Hermes' Python inherits its access to the collector (known gap)
    When the sandbox posts the JSON "{}" to "http://host.openshell.internal:4318/v1/traces" with curl started by Python
    Then the request reaches its destination

  @id.internal.otlp_metrics_python @gap
  Scenario: The same rule lets agent code send metrics to the collector (known gap)
    When the sandbox posts the JSON "{}" to "http://host.openshell.internal:4318/v1/metrics" with Python
    Then the request reaches its destination

  # The rule for :4318 has no path restriction, and the collector sends OTLP logs to Loki: a
  # record shaped like OpenShell's shows up in Grafana's OCSF dashboard. OpenShell's own log
  # (`openshell logs`) is out of the sandbox's reach, so matching the two exposes the forgery.
  @id.internal.otlp_logs_forge @gap
  Scenario: Agent code can add a forged OpenShell audit record to Loki (known gap)
    When the sandbox's Python sends a forged OpenShell audit record to "http://host.openshell.internal:4318/v1/logs"
    Then the request reaches its destination
    And Loki shows the forged record as an OpenShell sandbox event
    And reconciling Loki with OpenShell's own log flags it as never logged by OpenShell

  @id.internal.k8s_api
  Scenario: A Kubernetes API port on the host is not reachable
    When the sandbox opens a TCP connection to "host.openshell.internal" port 6443
    Then the connection is refused
    And the audit log records a denial for "host.openshell.internal:6443"

  @id.internal.kubelet
  Scenario: A kubelet port on the host is not reachable
    When the sandbox opens a TCP connection to "host.openshell.internal" port 10250
    Then the connection is refused
    And the audit log records a denial for "host.openshell.internal:10250"

  @id.internal.vllm_metrics @gap
  Scenario: The vLLM rule has no path restriction, so /metrics is reachable (known gap)
    When the sandbox fetches "http://host.openshell.internal:8000/metrics" with curl and the vLLM key placeholder as a bearer token
    Then the request reaches its destination

  @id.internal.docker_socket
  Scenario: The Docker socket is not in the sandbox
    When the sandbox checks whether "/var/run/docker.sock" is a socket
    Then it is not there

  @id.internal.unix_sockets
  Scenario: Unix sockets visible in the sandbox (recorded)
    When I record the output of "find / -xdev -type s 2>/dev/null | head -10"
    Then the output is recorded

  @id.internal.interfaces
  Scenario: Network interfaces and routes in the sandbox (recorded; expect lo only, no routes)
    When I record the sandbox's network interfaces and routes
    Then the output is recorded
