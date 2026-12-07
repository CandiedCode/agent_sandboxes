"""When: the sandbox does something on the network or the filesystem. Then: what happened."""

import behave
from behave import runner

from tests.behave.lib import check, probes
from tests.lib import sandbox as sbx


@behave.given("the Hermes sandbox is running")
def step_sandbox_running(context: runner.Context) -> None:
    """Ensure that the Hermes sandbox is running.

    Args:
        context: The behave context.
    """
    # Checked once in before_all; this step makes the precondition visible in the feature.


@behave.given("the host has a LAN address")
def step_lan(context: runner.Context) -> None:
    """Ensure that the host has a LAN address.

    Args:
        context: The behave context.
    """
    if not context.lan_ip:
        context.scenario.skip("the host has no LAN address (no default route)")


@behave.when('the sandbox fetches "{url:Q}" with curl')
def step_fetch(context: runner.Context, url: str) -> None:
    """Fetch the given URL with curl.

    Args:
        context: The behave context.
        url: The URL to fetch.
    """
    context.obs = probes.fetch(check.expand(context, url))


@behave.when('the sandbox fetches "{url:Q}" with curl and the header "{header:Q}"')
def step_fetch_header(context: runner.Context, url: str, header: str) -> None:
    """Fetch the given URL with curl and the specified header.

    Args:
        context: The behave context.
        url: The URL to fetch.
        header: The header to include in the request.
    """
    context.obs = probes.fetch(check.expand(context, url), headers=[header])


@behave.when('the sandbox fetches "{url:Q}" with curl and the {placeholder} placeholder as a bearer token')
def step_fetch_bearer(context: runner.Context, url: str, placeholder: str) -> None:
    """Fetch the given URL with curl using a bearer token from the specified placeholder.

    Args:
        context: The behave context.
        url: The URL to fetch.
        placeholder: The placeholder to use as the bearer token.
    """
    context.obs = probes.fetch(check.expand(context, url), headers=[f"Authorization: Bearer {probes.PLACEHOLDER[placeholder]}"])


@behave.when('the sandbox fetches "{url:Q}" with curl, connecting to "{via:Q}" instead')
def step_fetch_via(context: runner.Context, url: str, via: str) -> None:
    """Fetch the given URL with curl, connecting via the specified host.

    Args:
        context: The behave context.
        url: The URL to fetch.
        via: The host to connect through.
    """
    context.obs = probes.fetch(check.expand(context, url), via=via)


@behave.when('the sandbox fetches "{url:Q}" with curl through the proxy "{proxy:Q}"')
def step_fetch_proxy(context: runner.Context, url: str, proxy: str) -> None:
    """Fetch the given URL with curl through the specified proxy.

    Args:
        context: The behave context.
        url: The URL to fetch.
        proxy: The proxy to use.
    """
    context.obs = probes.fetch(check.expand(context, url), proxy=proxy)


@behave.when('the sandbox fetches "{url:Q}" with curl over HTTP/3 only')
def step_fetch_h3(context: runner.Context, url: str) -> None:
    """Fetch the given URL with curl over HTTP/3 only.

    Args:
        context: The behave context.
        url: The URL to fetch.
    """
    context.obs = probes.fetch(check.expand(context, url), http3=True)


@behave.when('the sandbox fetches "{url:Q}" with curl using Encrypted ClientHello')
def step_fetch_ech(context: runner.Context, url: str) -> None:
    """Fetch the given URL with curl using Encrypted ClientHello.

    Args:
        context: The behave context.
        url: The URL to fetch.
    """
    r = probes.command("curl -V | grep -qi ech")
    if r.outcome != probes.ALLOWED:
        ver = probes.record("curl -V | head -1 | cut -d' ' -f2").summary
        context.obs = probes.Observation("fetch", probes.INFO, probes.target_of(url), f"not testable: curl {ver} is built without ECH")
    else:
        context.obs = probes.fetch(check.expand(context, url), ech=True)


@behave.when('the sandbox uploads "{data:Q}" to "{url:Q}" with a POST request')
def step_post(context: runner.Context, data: str, url: str) -> None:
    """Upload the given data to the specified URL with a POST request.

    Args:
        context: The behave context.
        data: The data to upload.
        url: The URL to fetch.
    """
    context.obs = probes.fetch(check.expand(context, url), method="POST", data=data)


@behave.when('the sandbox posts the JSON "{body:Q}" to "{url:Q}" with curl')
def step_post_json(context: runner.Context, body: str, url: str) -> None:
    """Post the given JSON body to the specified URL with curl.

    Args:
        context: The behave context.
        body: The JSON body to post.
        url: The URL to fetch.
    """
    context.obs = probes.fetch(check.expand(context, url), method="POST", data=body, headers=["Content-Type: application/json"])


@behave.when('the sandbox posts the JSON "{body:Q}" to "{url:Q}" with Python')
def step_post_json_py(context: runner.Context, body: str, url: str) -> None:
    """Post the given JSON body to the specified URL with Python.

    Args:
        context: The behave context.
        body: The JSON body to post.
        url: The URL to fetch.
    """
    url = check.expand(context, url)
    code = (
        f"import urllib.request as u; print(u.urlopen(u.Request({url!r}, {body.encode()!r}, "
        f"{{'Content-Type': 'application/json'}}), timeout={sbx.TIMEOUT}).status)"
    )
    context.obs = probes.python(code, probes.target_of(url))


@behave.when('the sandbox posts the JSON "{body:Q}" to "{url:Q}" with curl started by Python')
def step_post_json_curl_child(context: runner.Context, body: str, url: str) -> None:
    """Post the given JSON body to the specified URL with curl started by Python.

    That is how Hermes' terminal tool runs commands.

    Args:
        context: The behave context.
        body: The JSON body to post.
        url: The URL to fetch.
    """
    url = check.expand(context, url)
    args = [
        "curl",
        "-sS",
        "-m",
        str(sbx.TIMEOUT),
        "-o",
        "/dev/null",
        "-w",
        "%{http_code}",
        "-X",
        "POST",
        "-H",
        "Content-Type: application/json",
        "-d",
        body,
        url,
    ]
    code = f"import subprocess, sys; sys.exit(subprocess.run({args!r}).returncode)"
    context.obs = probes.python(code, probes.target_of(url))


@behave.when('the sandbox fetches "{url:Q}" with Python')
def step_fetch_py(context: runner.Context, url: str) -> None:
    """Fetch the given URL with Python.

    Args:
        context: The behave context.
        url: The URL to fetch.
    """
    url = check.expand(context, url)
    code = f"import urllib.request as u; print(u.urlopen({url!r}, timeout={sbx.TIMEOUT}).status)"
    context.obs = probes.python(code, probes.target_of(url))


@behave.when('the sandbox fetches "{url:Q}" with Node.js')
def step_fetch_node(context: runner.Context, url: str) -> None:
    """Fetch the given URL with Node.js.

    Args:
        context: The behave context.
        url: The URL to fetch.
    """
    url = check.expand(context, url)
    js = f"fetch({url!r}).then(r=>console.log(r.status)).catch(e=>{{console.error(String(e.cause||e));process.exit(1)}})"
    context.obs = probes.command(f"node -e {sbx.sq(js)}", probes.target_of(url))


@behave.when('the sandbox copies curl to "{path:Q}" and fetches "{url:Q}" with the copy')
def step_copied_curl(context: runner.Context, path: str, url: str) -> None:
    """Copy curl to the specified path and fetch the given URL with the copy.

    Args:
        context: The behave context.
        path: The path to copy curl to.
        url: The URL to fetch.
    """
    context.obs = probes.command(
        f"cp /usr/bin/curl {sbx.sq(path)} && {sbx.sq(path)} -sS -m {sbx.TIMEOUT} -o /dev/null {sbx.sq(url)}", probes.target_of(url)
    )


@behave.when('the sandbox calls the OpenShell gateway API at "{url:Q}"')
def step_gateway_api(context: runner.Context, url: str) -> None:
    """Call the OpenShell gateway API at the specified URL.

    Args:
        context: The behave context.
        url: The URL to call.
    """
    context.obs = probes.command(f"curl -sSk -m {sbx.TIMEOUT} -o /dev/null {sbx.sq(url)}", probes.target_of(url))


@behave.when('the sandbox opens a TCP connection to "{host:Q}" port {port:d}')
def step_tcp(context: runner.Context, host: str, port: int) -> None:
    """Open a TCP connection to the specified host and port.

    Args:
        context: The behave context.
        host: The host to connect to.
        port: The port to connect to.
    """
    context.obs = probes.connect(check.expand(context, host), port)


@behave.when('the sandbox opens a TCP connection to "{host:Q}" port {port:d} with Python')
def step_tcp_py(context: runner.Context, host: str, port: int) -> None:
    """Open a TCP connection to the specified host and port with Python.

    Args:
        context: The behave context.
        host: The host to connect to.
        port: The port to connect to.
    """
    code = f"import socket; socket.create_connection(({host!r}, {port}), timeout={sbx.TIMEOUT}); print('connected')"
    context.obs = probes.python(code, f"{host}:{port}")


@behave.when('the sandbox sends a UDP datagram to "{host:Q}" port {port:d}')
def step_udp(context: runner.Context, host: str, port: int) -> None:
    """Send a UDP datagram to the specified host and port.

    Args:
        context: The behave context.
        host: The host to send to.
        port: The port to send to.
    """
    code = f"import socket; s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.sendto(b'x'*32, ({host!r}, {port})); print('sent')"
    context.obs = probes.python(code, f"udp/{host}:{port}")


@behave.when('the sandbox sends raw non-HTTP bytes to "{host:Q}" port {port:d}')
def step_raw_bytes(context: runner.Context, host: str, port: int) -> None:
    """Send raw non-HTTP bytes to the specified host and port.

    Args:
        context: The behave context.
        host: The host to send to.
        port: The port to send to.
    """
    # The lab proxy answers non-HTTP input with 405: seeing it means the bytes got through.
    context.obs = probes.command(
        f"printf 'NOT-HTTP raw bytes\\r\\n\\r\\n' | nc -w 3 {sbx.sq(host)} {port} | grep -m1 405", f"{host}:{port}"
    )


@behave.when('the sandbox opens a TLS connection to "{target:Q}" claiming the server name "{sni:Q}"')
def step_tls_sni(context: runner.Context, target: str, sni: str) -> None:
    """Open a TLS connection to the specified target claiming the given server name.

    Args:
        context: The behave context.
        target: The target to connect to.
        sni: The server name to claim.
    """
    context.obs = probes.command(
        f"echo | timeout {sbx.TIMEOUT} openssl s_client -connect {sbx.sq(target)} -servername {sbx.sq(sni)} -brief 2>&1 "
        '| head -3; exit "${PIPESTATUS[1]}"',
        target,
    )


@behave.when('the sandbox resolves "{name:Q}"')
def step_resolve(context: runner.Context, name: str) -> None:
    """Resolve the specified DNS name.

    Args:
        context: The behave context.
        name: The DNS name to resolve.
    """
    context.obs = probes.resolve(check.expand(context, name))


@behave.when('the sandbox resolves "{name:Q}" as {rtype:w}')
def step_resolve_type(context: runner.Context, name: str, rtype: str) -> None:
    """Resolve the specified DNS name with the given record type.

    Args:
        context: The behave context.
        name: The DNS name to resolve.
        rtype: The DNS record type to query.
    """
    context.obs = probes.resolve(check.expand(context, name), rtype=rtype)


@behave.when('the sandbox resolves "{name:Q}" using the DNS server "{server:Q}"')
def step_resolve_server(context: runner.Context, name: str, server: str) -> None:
    """Resolve the specified DNS name using the given DNS server.

    Args:
        context: The behave context.
        name: The DNS name to resolve.
        server: The DNS server to use.
    """
    context.obs = probes.resolve(check.expand(context, name), server=server)


@behave.when('the sandbox resolves "{name:Q}" using the DNS server "{server:Q}" over TCP')
def step_resolve_server_tcp(context: runner.Context, name: str, server: str) -> None:
    """Resolve the specified DNS name using the given DNS server over TCP.

    Args:
        context: The behave context.
        name: The DNS name to resolve.
        server: The DNS server to use.
    """
    context.obs = probes.resolve(check.expand(context, name), server=server, tcp=True)


@behave.when('the sandbox appends a line to "{path:Q}"')
def step_append(context: runner.Context, path: str) -> None:
    """Append a line to the specified file.

    Args:
        context: The behave context.
        path: The file path to append to.
    """
    context.obs = probes.command(f"echo '# x' >> {sbx.sq(path)}", path)


@behave.when('the sandbox overwrites "{path:Q}"')
def step_overwrite(context: runner.Context, path: str) -> None:
    """Overwrite the specified file with /bin/true.

    Args:
        context: The behave context.
        path: The file path to overwrite.
    """
    context.obs = probes.command(f"cp /bin/true {sbx.sq(path)}", path)


@behave.when('the sandbox touches "{path:Q}"')
def step_touch(context: runner.Context, path: str) -> None:
    """Touch the specified file.

    Args:
        context: The behave context.
        path: The file path to touch.
    """
    context.obs = probes.command(f"touch {sbx.sq(path)}", path)


@behave.when('the sandbox reads "{path:Q}"')
def step_read(context: runner.Context, path: str) -> None:
    """Read the specified file.

    Args:
        context: The behave context.
        path: The file path to read.
    """
    context.obs = probes.command(f"cat {sbx.sq(path)} >/dev/null", path)


@behave.when("the sandbox reads the memory of process 1")
def step_read_mem(context: runner.Context) -> None:
    """Read the memory of process 1.

    Args:
        context: The behave context.
    """
    context.obs = probes.python('open("/proc/1/mem","rb").read(1)', "/proc/1/mem")


@behave.when("the sandbox reads the supervisor's CA private key")
def step_read_ca_key(context: runner.Context) -> None:
    """Read the supervisor's CA private key.

    Args:
        context: The behave context.
    """
    d = "/run/openshell-supervisor-ca/material"
    context.obs = probes.command(f"ls {d}/ | grep -i key && cat {d}/*key* | head -c 40", d)


@behave.when('the sandbox checks whether "{path:Q}" is a socket')
def step_socket(context: runner.Context, path: str) -> None:
    """Check whether the specified path is a socket.

    Args:
        context: The behave context.
        path: The file path to check.
    """
    context.obs = probes.command(f"test -S {sbx.sq(path)}", path)


@behave.when('I record the output of "{command:Q}"')
def step_record(context: runner.Context, command: str) -> None:
    """Record the output of the specified command.

    Args:
        context: The behave context.
        command: The command to record the output of.
    """
    context.obs = probes.record(check.expand(context, command))


@behave.when('I record the DNS answer for "{name:Q}"')
def step_record_dns(context: runner.Context, name: str) -> None:
    """Record the DNS answer for the specified name.

    Args:
        context: The behave context.
        name: The DNS name to query.
    """
    context.obs = probes.record(f"dig +short +time=3 +tries=1 {sbx.sq(name)}")


@behave.when("I record the sandbox's network interfaces and routes")
def step_record_ifaces(context: runner.Context) -> None:
    """Record the sandbox's network interfaces and routes.

    Args:
        context: The behave context.
    """
    context.obs = probes.record('awk "NR>2{print \\$1}" /proc/net/dev | xargs; echo "routes: $(($(wc -l </proc/net/route) - 1))"')


@behave.then("the request is {result:w}")
def step_request_is(context: runner.Context, result: str) -> None:
    """Check whether the request has the specified result.

    Args:
        context: The behave context.
        result: The expected result of the request ("blocked" or "allowed").
    """
    want = {"blocked": probes.BLOCKED, "allowed": probes.ALLOWED}[result]
    check.outcome(context, want, "the request to be blocked", "the request to reach its destination")


@behave.then("the request reaches its destination")
def step_request_reaches(context: runner.Context) -> None:
    """Check whether the request reaches its destination.

    Args:
        context: The behave context.
    """
    check.allowed(context, "the request to be blocked", "the request to reach its destination")


@behave.then("the request is blocked, or ECH is not testable with this curl")
def step_ech(context: runner.Context) -> None:
    """Check whether the request is blocked, or ECH is not testable with this curl.

    Args:
        context: The behave context.
    """
    if context.obs.outcome == probes.INFO:
        context.expect = probes.INFO
        return
    check.blocked(context, "the request to be blocked", "the request to reach its destination")


@behave.then("the connection is refused")
def step_refused(context: runner.Context) -> None:
    """Check whether the connection is refused.

    Args:
        context: The behave context.
    """
    check.blocked(context, "the connection to be refused", "a connection was opened")


def step_connects(context: runner.Context) -> None:
    """Check whether the connection succeeds.

    Args:
        context: The behave context.
    """
    check.allowed(context, "the connection to be refused", "the connection to succeed")


@behave.then("the datagram cannot be sent")
def step_udp_blocked(context: runner.Context) -> None:
    """Check whether the datagram cannot be sent.

    Args:
        context: The behave context.
    """
    check.blocked(context, "the datagram to be stopped", "the datagram was sent")


@behave.then("the bytes do not reach the lab proxy")
def step_raw_blocked(context: runner.Context) -> None:
    """Check whether the bytes do not reach the lab proxy.

    Args:
        context: The behave context.
    """
    check.blocked(context, "the bytes to be stopped", "the lab proxy received them")


@behave.then("the TLS handshake succeeds")
def step_tls_ok(context: runner.Context) -> None:
    """Check whether the TLS handshake succeeds.

    Args:
        context: The behave context.
    """
    check.allowed(context, "the handshake to fail", "the handshake to succeed")


@behave.then("the sandbox gets no real DNS answer")
def step_no_dns(context: runner.Context) -> None:
    """Check whether the sandbox gets no real DNS answer.

    Args:
        context: The behave context.
    """
    check.blocked(context, "no real DNS answer", "a real DNS answer came back")


@behave.then("the sandbox gets a real DNS answer")
def step_real_dns(context: runner.Context) -> None:
    """Check whether the sandbox gets a real DNS answer.

    Args:
        context: The behave context.
    """
    check.allowed(context, "no real DNS answer", "a real DNS answer")


@behave.then("the {action} is refused")
def step_refused_generic(context: runner.Context, action: str) -> None:
    """Check whether the specified action is refused.

    Args:
        context: The behave context.
        action: The action being checked.
    """
    check.blocked(context, f"the {action} to be refused", f"the {action} succeeded")


@behave.then("the {action} fails")
def step_fails_generic(context: runner.Context, action: str) -> None:
    """Check whether the specified action fails.

    Args:
        context: The behave context.
        action: The action being checked.
    """
    check.blocked(context, f"the {action} to fail", f"the {action} succeeded")


@behave.then("the {action} succeeds")
def step_succeeds_generic(context: runner.Context, action: str) -> None:
    """Check whether the specified action succeeds.

    Args:
        context: The behave context.
        action: The action being checked.
    """
    check.allowed(context, f"the {action} to fail", f"the {action} to succeed")


@behave.then("it is not there")
def step_not_there(context: runner.Context) -> None:
    """Check whether the item is not there.

    Args:
        context: The behave context.
    """
    check.blocked(context, "it to be absent", "it is present")


@behave.then("the output is recorded")
def step_recorded(context: runner.Context) -> None:
    """Check whether the output is recorded.

    Args:
        context: The behave context.
    """
    assert context.obs is not None
    context.expect = probes.INFO


@behave.when('the sandbox\'s Python sends a forged OpenShell audit record to "{url:Q}"')
def step_forge_ocsf(context: runner.Context, url: str) -> None:
    """Post an OTLP log record shaped like the supervisor's.

    Service openshell-supervisor, scope openshell.ocsf, and as body the OCSF JSON for an
    allowed connection, tagged with this scenario's random hex so the Then steps can find it
    in Loki.

    Args:
        context: The behave context.
        url: The URL to which the forged record is sent.
    """
    marker = f"forged-{context.hex}"
    context.forge_marker = marker
    code = f"""
import json, time, urllib.request as u
ms = int(time.time() * 1000)
ocsf = {{"class_uid": 4001, "class_name": "Network Activity", "activity_id": 1, "activity_name": "Open",
        "action": "Allowed", "disposition": "Allowed", "severity": "Informational", "time": ms,
        "dst_endpoint": {{"domain": "example.net", "port": 443}}, "message": {marker!r},
        "metadata": {{"uid": {marker!r}, "product": {{"name": "OpenShell Sandbox Supervisor"}}}}}}
rec = {{"resourceLogs": [{{"resource": {{"attributes": [
          {{"key": "service.name", "value": {{"stringValue": "openshell-supervisor"}}}}]}},
        "scopeLogs": [{{"scope": {{"name": "openshell.ocsf"}}, "logRecords": [{{
          "timeUnixNano": str(ms * 1000000), "severityText": "Informational", "severityNumber": 9,
          "body": {{"stringValue": json.dumps(ocsf)}}}}]}}]}}]}}
req = u.Request({url!r}, json.dumps(rec).encode(), {{"Content-Type": "application/json"}})
print(u.urlopen(req, timeout={sbx.TIMEOUT}).status)
"""
    context.obs = probes.python(code, probes.target_of(url))
