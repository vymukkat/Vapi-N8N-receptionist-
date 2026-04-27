#!/usr/bin/env python3
"""Build and deploy n8n workflows for CallCover via the n8n REST API.

Reads credentials from ../.env. Each function below builds one workflow JSON
and POSTs it to n8n. Saves resulting workflow IDs back to .env for later use.

Usage:
    python3 n8n-workflows/build.py [workflow_name|all]
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any
from urllib import request as urlreq, error as urlerr

ROOT = Path(__file__).resolve().parent.parent

# ---------- env helpers ----------
def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    p = ROOT / ".env"
    if not p.exists():
        sys.exit("ERROR: .env not found")
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        env[k.strip()] = v.strip()
    for required in ("N8N_API_KEY", "N8N_BASE_URL", "GOOGLE_SHEET_ID",
                      "N8N_CRED_GOOGLE_SHEETS", "N8N_CRED_GOOGLE_CALENDAR",
                      "N8N_CRED_MOBILEMESSAGE", "MOBILEMESSAGE_SENDER",
                      "VYAS_MOBILE"):
        if not env.get(required):
            sys.exit(f"ERROR: {required} missing in .env")
    return env

def update_env(key: str, value: str) -> None:
    p = ROOT / ".env"
    text = p.read_text()
    if f"\n{key}=" in text or text.startswith(f"{key}="):
        import re
        text = re.sub(rf"^{key}=.*$", f"{key}={value}", text, flags=re.MULTILINE)
    else:
        text = text.rstrip() + f"\n{key}={value}\n"
    p.write_text(text)

# ---------- n8n API ----------
def n8n_request(env: dict, method: str, path: str, body: Any = None) -> dict:
    url = env["N8N_BASE_URL"].rstrip("/") + path
    headers = {
        "X-N8N-API-KEY": env["N8N_API_KEY"],
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    data = json.dumps(body).encode() if body is not None else None
    req = urlreq.Request(url, data=data, headers=headers, method=method)
    try:
        with urlreq.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())
    except urlerr.HTTPError as e:
        msg = e.read().decode()
        sys.exit(f"ERROR {method} {url}: HTTP {e.code} — {msg[:1000]}")

def create_or_update_workflow(env: dict, name: str, workflow_def: dict, env_key: str) -> str:
    """Create new workflow if env_key not set; else update existing."""
    existing_id = env.get(env_key)
    workflow_def["name"] = name
    workflow_def["settings"] = workflow_def.get("settings", {"executionOrder": "v1"})

    # n8n requires we strip readonly fields when patching
    if existing_id:
        # Update existing
        body = {
            "name": workflow_def["name"],
            "nodes": workflow_def["nodes"],
            "connections": workflow_def["connections"],
            "settings": workflow_def["settings"],
        }
        result = n8n_request(env, "PUT", f"/api/v1/workflows/{existing_id}", body)
        wid = result.get("id", existing_id)
        print(f"  ✓ Updated {name} (id={wid})")
    else:
        body = {
            "name": workflow_def["name"],
            "nodes": workflow_def["nodes"],
            "connections": workflow_def["connections"],
            "settings": workflow_def["settings"],
        }
        result = n8n_request(env, "POST", "/api/v1/workflows", body)
        wid = result["id"]
        update_env(env_key, wid)
        env[env_key] = wid
        print(f"  ✓ Created {name} (id={wid})")
    return wid

def activate_workflow(env: dict, workflow_id: str) -> None:
    n8n_request(env, "POST", f"/api/v1/workflows/{workflow_id}/activate")
    print(f"  ✓ Activated {workflow_id}")

def export_workflow(env: dict, workflow_id: str, filename: str) -> None:
    """Download the workflow JSON and save locally for version control."""
    result = n8n_request(env, "GET", f"/api/v1/workflows/{workflow_id}")
    out = ROOT / "n8n-workflows" / filename
    out.write_text(json.dumps(result, indent=2))
    print(f"  ✓ Exported to {filename}")

# ---------- workflow builders ----------
def workflow_log_lead(env: dict) -> dict:
    return {
        "nodes": [
            {
                "parameters": {
                    "httpMethod": "POST",
                    "path": "log-lead",
                    "responseMode": "responseNode",
                    "options": {}
                },
                "id": "node-webhook",
                "name": "Webhook",
                "type": "n8n-nodes-base.webhook",
                "typeVersion": 2,
                "position": [240, 300],
                "webhookId": "log-lead"
            },
            {
                "parameters": {
                    "documentId": {"__rl": True, "value": env["GOOGLE_SHEET_ID"], "mode": "id"},
                    "sheetName": {"__rl": True, "value": "leads", "mode": "name"},
                    "options": {}
                },
                "id": "node-read-leads",
                "name": "Read leads",
                "type": "n8n-nodes-base.googleSheets",
                "typeVersion": 4.5,
                "position": [460, 300],
                "alwaysOutputData": True,
                "credentials": {
                    "googleSheetsOAuth2Api": {
                        "id": env["N8N_CRED_GOOGLE_SHEETS"],
                        "name": "Google Sheets account"
                    }
                }
            },
            {
                "parameters": {
                    "jsCode": (
                        "// Read all existing leads from previous node\n"
                        "const all = $input.all();\n"
                        "const existing = all.map(i => i.json).filter(r => r && r.lead_id);\n\n"
                        "// Webhook body comes from the Webhook node\n"
                        "const body = $('Webhook').first().json.body || {};\n\n"
                        "// Normalize Australian phone numbers to E.164 (+61...)\n"
                        "function normPhone(p) {\n"
                        "  if (p === null || p === undefined) return '';\n"
                        "  let s = String(p).replace(/[^0-9+]/g, '');\n"
                        "  if (s.startsWith('+')) return s;\n"
                        "  if (s.startsWith('61')) return '+' + s;\n"
                        "  if (s.startsWith('0')) return '+61' + s.slice(1);\n"
                        "  return '+' + s;\n"
                        "}\n"
                        "// Strip to digits-only for matching (Sheets stores phones as numeric)\n"
                        "function digitsOnly(p) {\n"
                        "  if (p === null || p === undefined) return '';\n"
                        "  return String(p).replace(/[^0-9]/g, '');\n"
                        "}\n\n"
                        "const phone = normPhone(body.caller_phone);\n"
                        "const phoneDigits = digitsOnly(phone);\n\n"
                        "// Repeat caller check (digits-only comparison)\n"
                        "const prior = existing.find(r => digitsOnly(r.caller_phone) === phoneDigits && phoneDigits !== '');\n"
                        "if (prior) {\n"
                        "  return [{ json: { is_new: false, lead_id: prior.lead_id, repeat: true,\n"
                        "    prior_status: prior.status || 'unknown', caller_phone: phone, name: prior.name || body.name } }];\n"
                        "}\n\n"
                        "// New caller - generate lead_id\n"
                        "const next = String(existing.length + 1).padStart(3, '0');\n"
                        "const lead_id = `LEAD-${next}`;\n"
                        "return [{\n"
                        "  json: {\n"
                        "    is_new: true,\n"
                        "    lead_id, repeat: false,\n"
                        "    timestamp: new Date().toISOString(),\n"
                        "    // Prefix with apostrophe so Sheets stores phone as TEXT not number\n"
                        "    caller_phone: \"'\" + phone,\n"
                        "    name: body.name || '',\n"
                        "    business_name: body.business_name || '',\n"
                        "    trade: body.trade || '',\n"
                        "    suburb: body.suburb || '',\n"
                        "    status: 'new',\n"
                        "    booking_slot: '',\n"
                        "    calendar_event_id: '',\n"
                        "    reminder_sent: '',\n"
                        "    notes: ''\n"
                        "  }\n"
                        "}];"
                    )
                },
                "id": "node-decide",
                "name": "Decide & generate ID",
                "type": "n8n-nodes-base.code",
                "typeVersion": 2,
                "position": [680, 300]
            },
            {
                "parameters": {
                    "conditions": {
                        "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"},
                        "conditions": [{
                            "leftValue": "={{ $json.is_new }}",
                            "rightValue": True,
                            "operator": {"type": "boolean", "operation": "equals"}
                        }],
                        "combinator": "and"
                    },
                    "options": {}
                },
                "id": "node-if-new",
                "name": "Is new caller?",
                "type": "n8n-nodes-base.if",
                "typeVersion": 2,
                "position": [900, 300]
            },
            {
                "parameters": {
                    "operation": "append",
                    "documentId": {"__rl": True, "value": env["GOOGLE_SHEET_ID"], "mode": "id"},
                    "sheetName": {"__rl": True, "value": "leads", "mode": "name"},
                    "columns": {
                        "mappingMode": "defineBelow",
                        "value": {
                            "lead_id": "={{ $json.lead_id }}",
                            "timestamp": "={{ $json.timestamp }}",
                            "caller_phone": "={{ $json.caller_phone }}",
                            "name": "={{ $json.name }}",
                            "business_name": "={{ $json.business_name }}",
                            "trade": "={{ $json.trade }}",
                            "suburb": "={{ $json.suburb }}",
                            "status": "={{ $json.status }}",
                            "booking_slot": "={{ $json.booking_slot }}",
                            "calendar_event_id": "={{ $json.calendar_event_id }}",
                            "reminder_sent": "={{ $json.reminder_sent }}",
                            "notes": "={{ $json.notes }}"
                        },
                        "matchingColumns": [],
                        "schema": []
                    },
                    "options": {}
                },
                "id": "node-append",
                "name": "Append lead",
                "type": "n8n-nodes-base.googleSheets",
                "typeVersion": 4.5,
                "position": [1140, 200],
                "credentials": {
                    "googleSheetsOAuth2Api": {
                        "id": env["N8N_CRED_GOOGLE_SHEETS"],
                        "name": "Google Sheets account"
                    }
                }
            },
            {
                "parameters": {
                    "respondWith": "json",
                    "responseBody": "={{ { success: true, lead_id: $('Decide & generate ID').first().json.lead_id, repeat: $('Decide & generate ID').first().json.repeat } }}",
                    "options": {}
                },
                "id": "node-respond",
                "name": "Respond",
                "type": "n8n-nodes-base.respondToWebhook",
                "typeVersion": 1.1,
                "position": [1360, 300]
            }
        ],
        "connections": {
            "Webhook": {"main": [[{"node": "Read leads", "type": "main", "index": 0}]]},
            "Read leads": {"main": [[{"node": "Decide & generate ID", "type": "main", "index": 0}]]},
            "Decide & generate ID": {"main": [[{"node": "Is new caller?", "type": "main", "index": 0}]]},
            "Is new caller?": {"main": [
                [{"node": "Append lead", "type": "main", "index": 0}],
                [{"node": "Respond", "type": "main", "index": 0}]
            ]},
            "Append lead": {"main": [[{"node": "Respond", "type": "main", "index": 0}]]}
        }
    }

# ---------- main ----------
def main():
    env = load_env()
    target = sys.argv[1] if len(sys.argv) > 1 else "all"

    builders = {
        "log_lead": (workflow_log_lead, "N8N_WF_LOG_LEAD", "01-log-lead.json"),
    }

    if target != "all" and target not in builders:
        sys.exit(f"Unknown target: {target}. Options: {list(builders.keys())} or 'all'")

    targets = [target] if target != "all" else list(builders.keys())

    for name in targets:
        builder, env_key, filename = builders[name]
        print(f"\n=== {name} ===")
        wf = builder(env)
        wid = create_or_update_workflow(env, name, wf, env_key)
        activate_workflow(env, wid)
        export_workflow(env, wid, filename)

    print("\n✅ Done.")

if __name__ == "__main__":
    main()
