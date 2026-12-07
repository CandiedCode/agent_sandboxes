#!/usr/bin/env python3
"""Generate openshell-security.json (Grafana dashboard) from the panel list below.

    python3 -I environments/grafana/openshell/make_dashboard.py

Edit this file, not the JSON, then rerun it; Grafana reloads provisioned dashboards within 30 s.
Data sources are otel-lgtm's provisioned uids: loki, prometheus. Field names are OpenShell 0.1.11
OCSF events after LogQL `| json` (nested keys joined with _, e.g. dst_endpoint_domain).
"""

import json
import pathlib
from typing import Any

Panel = dict[str, Any]

LOKI = {"type": "loki", "uid": "loki"}
PROM = {"type": "prometheus", "uid": "prometheus"}
SUP = '{service_name="openshell-supervisor"} | json | device_container_name=~"$sandbox"'
ALL = '{service_name=~"openshell.*"} | json | device_container_name=~"$sandbox"'
DENIED = SUP + ' | action="Denied"'
ALLOWED = SUP + ' | action="Allowed"'
# Destination for network/HTTP events. Detection findings keep theirs in an array (evidences),
# which `| json` skips, so they have none and are left out of destination panels.
DEST = ' | label_format dest="{{or .dst_endpoint_domain .http_request_url_hostname .dst_endpoint_ip}}" | dest!=""'

panels: list[Panel] = []
_id, _y = [0], [0]  # last panel id, current row's y (lists, so the helpers can change them)


def nid() -> int:
    """Return the next panel id.

    Returns:
        A new id, one more than the last.
    """
    _id[0] += 1
    return _id[0]


def row(title: str) -> None:
    """Start a row: add its header panel and move down one unit.

    Args:
        title: The row's title.
    """
    panels.append(
        {
            "type": "row",
            "title": title,
            "id": nid(),
            "collapsed": False,
            "gridPos": {"h": 1, "w": 24, "x": 0, "y": _y[0]},
            "panels": [],
        }
    )
    _y[0] += 1


def place(p: Panel, w: int, h: int, x: int) -> None:
    """Add a panel at the current row's y.

    Args:
        p: The panel, without gridPos and id.
        w: Width in grid units (24 = full width).
        h: Height in grid units.
        x: Left edge in grid units.
    """
    p["gridPos"] = {"h": h, "w": w, "x": x, "y": _y[0]}
    p["id"] = nid()
    panels.append(p)


def stat(title: str, expr: str, x: int, color: str = "text", desc: str = "") -> None:
    """Add a 4x4 single-number panel.

    Args:
        title: The panel's title.
        expr: The LogQL query (instant).
        x: Left edge in grid units.
        color: The number's color.
        desc: The panel's description (its tooltip).
    """
    place(
        {
            "type": "stat",
            "title": title,
            "description": desc,
            "datasource": LOKI,
            "targets": [{"refId": "A", "datasource": LOKI, "expr": expr, "queryType": "instant"}],
            "options": {
                "reduceOptions": {"calcs": ["lastNotNull"]},
                "colorMode": "value",
                "graphMode": "none",
                "textMode": "value",
            },
            "fieldConfig": {
                "defaults": {
                    "color": {"mode": "fixed", "fixedColor": color},
                    "noValue": "0",
                    "unit": "short",
                },
                "overrides": [],
            },
        },
        4,
        4,
        x,
    )


def timeseries(
    title: str,
    targets: list[dict[str, str]],
    w: int,
    x: int,
    ds: dict[str, str] | None = None,
    desc: str = "",
    unit: str = "short",
    stack: bool = True,
) -> None:
    """Add a time series panel, 8 units high.

    Args:
        title: The panel's title.
        targets: The queries: each an expr and, optionally, legendFormat and other target fields.
        w: Width in grid units.
        x: Left edge in grid units.
        ds: The data source: LOKI (the default) or PROM.
        desc: The panel's description (its tooltip).
        unit: The y axis unit.
        stack: Stacked bars when True; lines when False.
    """
    ds = ds or LOKI
    place(
        {
            "type": "timeseries",
            "title": title,
            "description": desc,
            "datasource": ds,
            "targets": [{"refId": chr(65 + i), "datasource": ds, **t} for i, t in enumerate(targets)],
            "fieldConfig": {
                "defaults": {
                    "unit": unit,
                    "custom": {
                        "drawStyle": "bars" if stack else "line",
                        "fillOpacity": 70 if stack else 10,
                        "stacking": {"mode": "normal" if stack else "none"},
                        "lineWidth": 1,
                    },
                },
                "overrides": [],
            },
            "options": {
                "legend": {
                    "displayMode": "table",
                    "placement": "right",
                    "calcs": ["sum"],
                },
                "tooltip": {"mode": "multi", "sort": "desc"},
            },
        },
        w,
        8,
        x,
    )


def table(title: str, expr: str, w: int, x: int, h: int = 8, desc: str = "", value: str = "count") -> None:
    """Add a table of an instant query's series, one row per label set, biggest value first.

    Args:
        title: The panel's title.
        expr: The LogQL query (instant).
        w: Width in grid units.
        x: Left edge in grid units.
        h: Height in grid units.
        desc: The panel's description (its tooltip).
        value: The name of the value column.
    """
    place(
        {
            "type": "table",
            "title": title,
            "description": desc,
            "datasource": LOKI,
            "targets": [
                {
                    "refId": "A",
                    "datasource": LOKI,
                    "expr": expr,
                    "queryType": "instant",
                    "legendFormat": "",
                }
            ],
            "transformations": [
                {"id": "labelsToFields", "options": {"mode": "columns"}},
                {"id": "merge", "options": {}},
                {
                    "id": "organize",
                    "options": {
                        "excludeByName": {"Time": True},
                        "renameByName": {"Value": value, "Value #A": value},
                    },
                },
                {"id": "sortBy", "options": {"sort": [{"field": value, "desc": True}]}},
            ],
            "options": {"showHeader": True, "cellHeight": "sm"},
            "fieldConfig": {
                "defaults": {"custom": {"align": "auto", "filterable": True}},
                "overrides": [],
            },
        },
        w,
        h,
        x,
    )


def logs(title: str, expr: str, w: int, x: int, h: int = 9, desc: str = "") -> None:
    """Add a logs panel, newest first.

    Args:
        title: The panel's title.
        expr: The LogQL query (range).
        w: Width in grid units.
        x: Left edge in grid units.
        h: Height in grid units.
        desc: The panel's description (its tooltip).
    """
    place(
        {
            "type": "logs",
            "title": title,
            "description": desc,
            "datasource": LOKI,
            "targets": [{"refId": "A", "datasource": LOKI, "expr": expr, "queryType": "range"}],
            "options": {
                "showTime": True,
                "wrapLogMessage": True,
                "sortOrder": "Descending",
                "enableLogDetails": True,
                "dedupStrategy": "none",
            },
        },
        w,
        h,
        x,
    )


def advance(h: int) -> None:
    """Move down past the panels just added, to start the next line of panels.

    Args:
        h: How far to move, in grid units: the height of the tallest panel on the line.
    """
    _y[0] += h


# ---- Overview ---------------------------------------------------------------------------
row("Overview (time range; purple bands = test runs and agent prompts)")
stat("Events", f"sum(count_over_time({ALL} [$__range]))", 0)
stat(
    "Denied",
    f"sum(count_over_time({DENIED} [$__range]))",
    4,
    "red",
    "action=Denied: network, DNS, HTTP and detection events the supervisor blocked",
)
stat("Allowed", f"sum(count_over_time({ALLOWED} [$__range]))", 8, "green")
stat(
    "Detection findings",
    f'sum(count_over_time({SUP} | is_alert="true" [$__range]))',
    12,
    "orange",
    "Host/SNI mismatch, credential sent to the wrong endpoint or slot, ...",
)
stat(
    "Distinct denied destinations",
    f"count(sum by (dest) (count_over_time({DENIED}{DEST} [$__range])))",
    16,
    "red",
)
stat(
    "Policy / config changes",
    f'sum(count_over_time({SUP} | class_name="Device Config State Change" [$__range]))',
    20,
    "blue",
    "Policy loads, DNS mappings, generation changes. A change you did not make = tampering evidence.",
)
advance(4)
timeseries(
    "Allowed vs denied, by event class",
    [
        {
            "expr": f'sum by (class_name, action) (count_over_time({SUP} | action=~"Allowed|Denied" [$__auto]))',
            "legendFormat": "{{action}} {{class_name}}",
        }
    ],
    24,
    0,
)
advance(8)

# ---- What was denied, why, and by whom ------------------------------------------------------
row("Denials: where, why, who")
table(
    "Top denied destinations",
    f"topk(25, sum by (dest, dst_endpoint_port) (count_over_time({DENIED}{DEST} [$__range])))",
    9,
    0,
    desc="DNS refusals carry only the name; TCP denials add IP (198.18.x = synthetic) and port.",
)
table(
    "Denials by reason",
    f"sum by (class_name, status_detail) (count_over_time({DENIED} [$__range]))",
    8,
    9,
    desc="policy_dns_ineligible: name not in policy. transparent_tcp_policy_denied: connect refused. "
    "policy_dns_observation_budget_exhausted: DNS observations rate-limited (an audit-volume signal). "
    "request_authority_mismatch / credential_*_mismatch: L7 checks.",
)
table(
    "Denials by process",
    f'sum by (actor_process_name, actor_process_parent_process_name) (count_over_time({DENIED} | actor_process_name!="" [$__range]))',
    7,
    17,
    desc="Binary that opened the connection, and its parent (bash = a shell tool call).",
)
advance(8)

# ---- What was allowed ------------------------------------------------------------------------
row("Allowed traffic: which rules and requests are in use")
table(
    "Policy rules used (allowed connections)",
    f'sum by (firewall_rule_name, dst_endpoint_domain, dst_endpoint_port) (count_over_time({ALLOWED} | firewall_rule_name!="" [$__range]))',
    9,
    0,
    desc="Rules that never show up here are candidates to remove from the preset.",
)
table(
    "HTTP requests (L7-inspected)",
    f"sum by (action, http_request_http_method, http_request_url_hostname, http_request_url_port, http_request_url_path, http_response_code) "
    f'(count_over_time({SUP} | class_name="HTTP Activity" [$__range]))',
    15,
    9,
    desc="Method, host, path and response for endpoints with L7 inspection (tls: terminate).",
)
advance(8)

# ---- Event streams ---------------------------------------------------------------------------
row("Event streams")
logs(
    "Detection findings",
    SUP + ' | is_alert="true" | line_format "{{.finding_info_uid}}  {{.finding_info_title}}  {{.message}}"',
    12,
    0,
)
logs(
    "Policy and config changes",
    SUP + ' | class_name="Device Config State Change" | line_format "{{.message}}"',
    12,
    12,
)
advance(9)
logs(
    "All OCSF events (expand a line for every field; trace_id links to Tempo)",
    ALL + ' | line_format "{{.action}} {{.class_name}}:{{.activity_name}}  '
    '{{or .actor_process_name \\"-\\"}} -> {{or .dst_endpoint_domain .http_request_url_hostname .dst_endpoint_ip \\"-\\"}}'
    '{{if .dst_endpoint_port}}:{{.dst_endpoint_port}}{{end}}  {{.status_detail}}  {{.message}}"',
    24,
    0,
    h=12,
)
advance(12)

# ---- Rule drafts (policy prover) -------------------------------------------------------------
# Drafts and the prover's verdicts are not OCSF events in 0.1.11 (read them with
# `make openshell/rules`); what people and tools do with drafts is, as gateway API Activity.
# Resources (which sandbox) is an array, which `| json` skips: no $sandbox filter here.
DRAFT_OPS = '{service_name="openshell-gateway"} | json | class_uid="6003" | api_operation=~".*DraftChunk.*|UpdateConfig"'
row("Rule drafts: who approved, rejected or cleared what (the prover's verdicts: make openshell/rules)")
stat(
    "Draft approvals",
    f'sum(count_over_time({DRAFT_OPS} | api_operation=~"Approve.*" [$__range]))',
    0,
    "red",
    "ApproveDraftChunk / ApproveAllDraftChunks: each one widened the sandbox's policy. Approvals by auto "
    "mode may not appear here (the gateway approves without an API call).",
)
place(
    {
        "type": "logs",
        "title": "Draft and setting changes",
        "datasource": LOKI,
        "description": "Approve, reject, edit, undo, clear drafts; settings such as proposal_approval_mode.",
        "targets": [
            {
                "refId": "A",
                "datasource": LOKI,
                "queryType": "range",
                "expr": DRAFT_OPS + ' | line_format "{{.api_operation}}  {{.actor_user_uid}}  '
                '{{.src_endpoint_ip}}  {{.status}}  {{.message}}"',
            }
        ],
        "options": {
            "showTime": True,
            "wrapLogMessage": True,
            "sortOrder": "Descending",
            "enableLogDetails": True,
            "dedupStrategy": "none",
        },
    },
    20,
    6,
    4,
)
advance(6)

# ---- Gateway health (Prometheus, via gateway.toml [openshell.gateway.otlp.metrics]) ----------
row("Gateway health (metrics pushed over OTLP)")
timeseries(
    "Gateway OCSF export: queued vs exported",
    [
        {
            "expr": "sum(increase(openshell_ocsf_otlp_queued_total[$__rate_interval]))",
            "legendFormat": "queued",
        },
        {
            "expr": "sum(increase(openshell_ocsf_otlp_exported_total[$__rate_interval]))",
            "legendFormat": "exported",
        },
        {
            "expr": "sum(openshell_ocsf_otlp_queued_total) - sum(openshell_ocsf_otlp_exported_total)",
            "legendFormat": "backlog (queued - exported)",
        },
    ],
    8,
    0,
    ds=PROM,
    stack=False,
    desc="The gateway's own OCSF events (API, SSH). Supervisors export theirs directly and "
    "publish no counters; compare their volume with the Loki panels above.",
)
timeseries(
    "Policy apply results",
    [
        {
            "expr": "sum by (outcome, source) (increase(openshell_supervisor_policy_apply_results_total[$__rate_interval]))",
            "legendFormat": "{{outcome}} ({{source}})",
        }
    ],
    8,
    8,
    ds=PROM,
    desc="Each policy load reported by a supervisor. Unexpected loads = someone changed the policy.",
)
timeseries(
    "gRPC requests by method",
    [
        {
            "expr": "sum by (method, code) (increase(openshell_server_grpc_requests_total[$__rate_interval]))",
            "legendFormat": "{{method}} ({{code}})",
        }
    ],
    8,
    16,
    ds=PROM,
)
advance(8)
timeseries(
    "gRPC latency p95",
    [
        {
            "expr": "histogram_quantile(0.95, sum by (le, method) (rate(openshell_server_grpc_request_duration_seconds_bucket[$__rate_interval])))",
            "legendFormat": "{{method}}",
        }
    ],
    12,
    0,
    ds=PROM,
    unit="s",
    stack=False,
)
timeseries(
    "Supervisor sessions / relay",
    [
        {
            "expr": "sum(openshell_server_supervisor_sessions_ratio)",
            "legendFormat": "supervisor sessions",
        },
        {
            "expr": "sum(openshell_server_relay_pending_ratio)",
            "legendFormat": "relay pending",
        },
        {
            "expr": "sum(increase(openshell_server_relay_rejected_total[$__rate_interval]))",
            "legendFormat": "relay rejected",
        },
    ],
    12,
    12,
    ds=PROM,
    stack=False,
)
advance(8)

dashboard = {
    "uid": "openshell-ocsf",
    "title": "OpenShell security (OCSF)",
    "description": "OCSF audit events from the OpenShell supervisors and gateway (Loki), test-run "
    "annotations, and gateway metrics. Generated by make_dashboard.py.",
    "tags": ["openshell", "ocsf", "security"],
    "timezone": "browser",
    "refresh": "30s",
    "time": {"from": "now-1h", "to": "now"},
    "schemaVersion": 39,
    "editable": True,
    "graphTooltip": 1,
    "templating": {
        "list": [
            {
                "name": "sandbox",
                "label": "Sandbox (regex)",
                "type": "textbox",
                "query": ".*",
                "current": {"text": ".*", "value": ".*"},
                "description": "Regex on the sandbox name (device_container_name), e.g. hermes",
            }
        ]
    },
    "annotations": {
        "list": [
            {
                "builtIn": 1,
                "datasource": {"type": "grafana", "uid": "-- Grafana --"},
                "enable": True,
                "hide": True,
                "iconColor": "rgba(0, 211, 255, 1)",
                "name": "Annotations & Alerts",
                "type": "dashboard",
            },
            {
                "datasource": {"type": "grafana", "uid": "-- Grafana --"},
                "enable": True,
                "iconColor": "purple",
                "name": "Test runs",
                "target": {
                    "type": "tags",
                    "tags": ["openshell-test"],
                    "matchAny": True,
                    "limit": 500,
                },
            },
        ]
    },
    "links": [
        {
            "title": "Explore OCSF in Loki",
            "type": "link",
            "icon": "external link",
            "url": "/explore?left=%7B%22datasource%22:%22loki%22,%22queries%22:%5B%7B%22refId%22:%22A%22,"
            "%22expr%22:%22%7Bservice_name%3D~%5C%22openshell.%2A%5C%22%7D%20%7C%20json%22%7D%5D%7D",
        }
    ],
    "panels": panels,
}
out = pathlib.Path(__file__).with_name("openshell-security.json")
out.write_text(json.dumps(dashboard, indent=2) + "\n", encoding="utf-8")
print(f"wrote {out} ({len(panels)} panels)")
