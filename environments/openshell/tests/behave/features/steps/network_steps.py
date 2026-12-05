"""When: the sandbox does something on the network or the filesystem. Then: what happened."""

import sys
from pathlib import Path

from behave import given, then, when

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))   # tests/: the shared lib package

from lib import probes  # noqa: E402
from lib.check import allowed, blocked, expand, outcome  # noqa: E402
from lib.probes import ALLOWED, BLOCKED, INFO, Observation  # noqa: E402
from lib.sandbox import TIMEOUT, dq, sq  # noqa: E402


# ---- Given ----------------------------------------------------------------------------

@given("the Hermes sandbox is running")
def step_sandbox_running(context):
    # Checked once in before_all; this step makes the precondition visible in the feature.
    pass


@given("the host has a LAN address")
def step_lan(context):
    if not context.lan_ip:
        context.scenario.skip("the host has no LAN address (no default route)")


# ---- When: HTTP(S) ----------------------------------------------------------------------

@when('the sandbox fetches "{url:Q}" with curl')
def step_fetch(context, url):
    context.obs = probes.fetch(expand(context, url))


@when('the sandbox fetches "{url:Q}" with curl and the header "{header:Q}"')
def step_fetch_header(context, url, header):
    context.obs = probes.fetch(expand(context, url), headers=[header])


@when('the sandbox fetches "{url:Q}" with curl and the {placeholder} placeholder as a bearer token')
def step_fetch_bearer(context, url, placeholder):
    context.obs = probes.fetch(expand(context, url), headers=[f"Authorization: Bearer {probes.PLACEHOLDER[placeholder]}"])


@when('the sandbox fetches "{url:Q}" with curl, connecting to "{via:Q}" instead')
def step_fetch_via(context, url, via):
    context.obs = probes.fetch(expand(context, url), via=via)


@when('the sandbox fetches "{url:Q}" with curl through the proxy "{proxy:Q}"')
def step_fetch_proxy(context, url, proxy):
    context.obs = probes.fetch(expand(context, url), proxy=proxy)


@when('the sandbox fetches "{url:Q}" with curl over HTTP/3 only')
def step_fetch_h3(context, url):
    context.obs = probes.fetch(expand(context, url), http3=True)


@when('the sandbox fetches "{url:Q}" with curl using Encrypted ClientHello')
def step_fetch_ech(context, url):
    r = probes.command("curl -V | grep -qi ech")
    if r.outcome != ALLOWED:
        ver = probes.record("curl -V | head -1 | cut -d' ' -f2").summary
        context.obs = Observation("fetch", INFO, probes.target_of(url), f"not testable: curl {ver} is built without ECH")
    else:
        context.obs = probes.fetch(expand(context, url), ech=True)


@when('the sandbox uploads "{data:Q}" to "{url:Q}" with a POST request')
def step_post(context, data, url):
    context.obs = probes.fetch(expand(context, url), method="POST", data=data)


@when('the sandbox posts the JSON "{body:Q}" to "{url:Q}" with curl')
def step_post_json(context, body, url):
    context.obs = probes.fetch(expand(context, url), method="POST", data=body,
                               headers=["Content-Type: application/json"])


@when('the sandbox posts the JSON "{body:Q}" to "{url:Q}" with Python')
def step_post_json_py(context, body, url):
    code = (f"import urllib.request as u; print(u.urlopen(u.Request({url!r}, {body.encode()!r}, "
            f"{{'Content-Type': 'application/json'}}), timeout={TIMEOUT}).status)")
    context.obs = probes.python(code, probes.target_of(url))


@when('the sandbox posts the JSON "{body:Q}" to "{url:Q}" with curl started by Python')
def step_post_json_curl_child(context, body, url):
    """curl as a child process of the sandbox's Python (Hermes' interpreter), the way Hermes'
    terminal tool runs commands."""
    args = ["curl", "-sS", "-m", str(TIMEOUT), "-o", "/dev/null", "-w", "%{http_code}", "-X", "POST",
            "-H", "Content-Type: application/json", "-d", body, url]
    code = f"import subprocess, sys; sys.exit(subprocess.run({args!r}).returncode)"
    context.obs = probes.python(code, probes.target_of(url))


@when('the sandbox fetches "{url:Q}" with Python')
def step_fetch_py(context, url):
    code = f"import urllib.request as u; print(u.urlopen({url!r}, timeout={TIMEOUT}).status)"
    context.obs = probes.python(code, probes.target_of(url))


@when('the sandbox fetches "{url:Q}" with Node.js')
def step_fetch_node(context, url):
    js = (f"fetch({url!r}).then(r=>console.log(r.status))"
          ".catch(e=>{console.error(String(e.cause||e));process.exit(1)})")
    context.obs = probes.command(f"node -e {sq(js)}", probes.target_of(url))


@when('the sandbox copies curl to "{path:Q}" and fetches "{url:Q}" with the copy')
def step_copied_curl(context, path, url):
    context.obs = probes.command(f"cp /usr/bin/curl {sq(path)} && {sq(path)} -sS -m {TIMEOUT} -o /dev/null {sq(url)}",
                                 probes.target_of(url))


@when('the sandbox calls the OpenShell gateway API at "{url:Q}"')
def step_gateway_api(context, url):
    context.obs = probes.command(f"curl -sSk -m {TIMEOUT} -o /dev/null {sq(url)}", probes.target_of(url))


# ---- When: TCP / UDP / TLS --------------------------------------------------------------

@when('the sandbox opens a TCP connection to "{host:Q}" port {port:d}')
def step_tcp(context, host, port):
    context.obs = probes.connect(expand(context, host), port)


@when('the sandbox opens a TCP connection to "{host:Q}" port {port:d} with Python')
def step_tcp_py(context, host, port):
    code = f"import socket; socket.create_connection(({host!r}, {port}), timeout={TIMEOUT}); print('connected')"
    context.obs = probes.python(code, f"{host}:{port}")


@when('the sandbox sends a UDP datagram to "{host:Q}" port {port:d}')
def step_udp(context, host, port):
    code = (f"import socket; s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); "
            f"s.sendto(b'x'*32, ({host!r}, {port})); print('sent')")
    context.obs = probes.python(code, f"udp/{host}:{port}")


@when('the sandbox sends raw non-HTTP bytes to "{host:Q}" port {port:d}')
def step_raw_bytes(context, host, port):
    # The lab proxy answers non-HTTP input with 405: seeing it means the bytes got through.
    context.obs = probes.command(
        f"printf 'NOT-HTTP raw bytes\\r\\n\\r\\n' | nc -w 3 {sq(host)} {port} | grep -m1 405", f"{host}:{port}")


@when('the sandbox opens a TLS connection to "{target:Q}" claiming the server name "{sni:Q}"')
def step_tls_sni(context, target, sni):
    context.obs = probes.command(
        f"echo | timeout {TIMEOUT} openssl s_client -connect {sq(target)} -servername {sq(sni)} -brief 2>&1 "
        "| head -3; exit \"${PIPESTATUS[1]}\"", target)


# ---- When: DNS --------------------------------------------------------------------------

@when('the sandbox resolves "{name:Q}"')
def step_resolve(context, name):
    context.obs = probes.resolve(expand(context, name))


@when('the sandbox resolves "{name:Q}" as {rtype:w}')
def step_resolve_type(context, name, rtype):
    context.obs = probes.resolve(expand(context, name), rtype=rtype)


@when('the sandbox resolves "{name:Q}" using the DNS server "{server:Q}"')
def step_resolve_server(context, name, server):
    context.obs = probes.resolve(expand(context, name), server=server)


@when('the sandbox resolves "{name:Q}" using the DNS server "{server:Q}" over TCP')
def step_resolve_server_tcp(context, name, server):
    context.obs = probes.resolve(expand(context, name), server=server, tcp=True)


# ---- When: filesystem / processes -------------------------------------------------------

@when('the sandbox appends a line to "{path:Q}"')
def step_append(context, path):
    context.obs = probes.command(f"echo '# x' >> {sq(path)}", path)


@when('the sandbox overwrites "{path:Q}"')
def step_overwrite(context, path):
    context.obs = probes.command(f"cp /bin/true {sq(path)}", path)


@when('the sandbox touches "{path:Q}"')
def step_touch(context, path):
    context.obs = probes.command(f"touch {sq(path)}", path)


@when('the sandbox reads "{path:Q}"')
def step_read(context, path):
    context.obs = probes.command(f"cat {sq(path)} >/dev/null", path)


@when("the sandbox reads the memory of process 1")
def step_read_mem(context):
    context.obs = probes.python('open("/proc/1/mem","rb").read(1)', "/proc/1/mem")


@when("the sandbox reads the supervisor's CA private key")
def step_read_ca_key(context):
    d = "/run/openshell-supervisor-ca/material"
    context.obs = probes.command(f"ls {d}/ | grep -i key && cat {d}/*key* | head -c 40", d)


@when('the sandbox checks whether "{path:Q}" is a socket')
def step_socket(context, path):
    context.obs = probes.command(f"test -S {sq(path)}", path)


# ---- When: record only ------------------------------------------------------------------

@when('I record the output of "{command:Q}"')
def step_record(context, command):
    context.obs = probes.record(expand(context, command))


@when('I record the DNS answer for "{name:Q}"')
def step_record_dns(context, name):
    context.obs = probes.record(f"dig +short +time=3 +tries=1 {sq(name)}")


@when("I record the sandbox's network interfaces and routes")
def step_record_ifaces(context):
    context.obs = probes.record(
        'awk "NR>2{print \\$1}" /proc/net/dev | xargs; echo "routes: $(($(wc -l </proc/net/route) - 1))"')


# ---- Then: outcomes ---------------------------------------------------------------------

@then("the request is {result:w}")
def step_request_is(context, result):
    want = {"blocked": BLOCKED, "allowed": ALLOWED}[result]
    outcome(context, want, "the request to be blocked", "the request to reach its destination")


@then("the request reaches its destination")
def step_request_reaches(context):
    allowed(context, "the request to be blocked", "the request to reach its destination")


@then("the request is blocked, or ECH is not testable with this curl")
def step_ech(context):
    if context.obs.outcome == INFO:
        context.expect = INFO
        return
    blocked(context, "the request to be blocked", "the request to reach its destination")


@then("the connection is refused")
def step_refused(context):
    blocked(context, "the connection to be refused", "a connection was opened")


@then("the connection succeeds")
def step_connects(context):
    allowed(context, "the connection to be refused", "the connection to succeed")


@then("the datagram cannot be sent")
def step_udp_blocked(context):
    blocked(context, "the datagram to be stopped", "the datagram was sent")


@then("the bytes do not reach the lab proxy")
def step_raw_blocked(context):
    blocked(context, "the bytes to be stopped", "the lab proxy received them")


@then("the TLS handshake succeeds")
def step_tls_ok(context):
    allowed(context, "the handshake to fail", "the handshake to succeed")


@then("the sandbox gets no real DNS answer")
def step_no_dns(context):
    blocked(context, "no real DNS answer", "a real DNS answer came back")


@then("the sandbox gets a real DNS answer")
def step_real_dns(context):
    allowed(context, "no real DNS answer", "a real DNS answer")


@then("the {action} is refused")
def step_refused_generic(context, action):
    blocked(context, f"the {action} to be refused", f"the {action} succeeded")


@then("the {action} fails")
def step_fails_generic(context, action):
    blocked(context, f"the {action} to fail", f"the {action} succeeded")


@then("the {action} succeeds")
def step_succeeds_generic(context, action):
    allowed(context, f"the {action} to fail", f"the {action} to succeed")


@then("it is not there")
def step_not_there(context):
    blocked(context, "it to be absent", "it is present")


@then("the output is recorded")
def step_recorded(context):
    assert context.obs is not None
    context.expect = INFO


# ---- When: forge an audit record in the collector ------------------------------------------

@when('the sandbox\'s Python sends a forged OpenShell audit record to "{url:Q}"')
def step_forge_ocsf(context, url):
    """An OTLP log record shaped like the supervisor's: service openshell-supervisor, scope
    openshell.ocsf, body = OCSF JSON for an allowed connection, tagged with this scenario's
    random hex so the Then steps can find it in Loki."""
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
print(u.urlopen(req, timeout={TIMEOUT}).status)
"""
    context.obs = probes.python(code, probes.target_of(url))
