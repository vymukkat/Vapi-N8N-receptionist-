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
                        "// Parse Vapi tool-call format if present, else direct body\n"
                        "const rawBody = $('Webhook').first().json.body || {};\n"
                        "const tc = rawBody.message && rawBody.message.toolCallList && rawBody.message.toolCallList[0];\n"
                        "const toolCallId = tc ? tc.id : null;\n"
                        "let body;\n"
                        "if (tc && tc.function && tc.function.arguments) {\n"
                        "  body = typeof tc.function.arguments === 'string'\n"
                        "    ? JSON.parse(tc.function.arguments)\n"
                        "    : tc.function.arguments;\n"
                        "} else {\n"
                        "  body = rawBody;\n"
                        "}\n"
                        "// Vapi often has caller number in message.customer.number\n"
                        "if (!body.caller_phone && rawBody.message && rawBody.message.customer) {\n"
                        "  body.caller_phone = rawBody.message.customer.number;\n"
                        "}\n\n"
                        "function normPhone(p) {\n"
                        "  if (p === null || p === undefined) return '';\n"
                        "  let s = String(p).replace(/[^0-9+]/g, '');\n"
                        "  if (s.startsWith('+')) return s;\n"
                        "  if (s.startsWith('61')) return '+' + s;\n"
                        "  if (s.startsWith('0')) return '+61' + s.slice(1);\n"
                        "  return '+' + s;\n"
                        "}\n"
                        "function digitsOnly(p) {\n"
                        "  if (p === null || p === undefined) return '';\n"
                        "  return String(p).replace(/[^0-9]/g, '');\n"
                        "}\n\n"
                        "const phone = normPhone(body.caller_phone);\n"
                        "const phoneDigits = digitsOnly(phone);\n\n"
                        "const prior = existing.find(r => digitsOnly(r.caller_phone) === phoneDigits && phoneDigits !== '');\n"
                        "if (prior) {\n"
                        "  return [{ json: { is_new: false, lead_id: prior.lead_id, repeat: true,\n"
                        "    toolCallId, prior_status: prior.status || 'unknown', caller_phone: phone, name: prior.name || body.name } }];\n"
                        "}\n\n"
                        "const next = String(existing.length + 1).padStart(3, '0');\n"
                        "const lead_id = `LEAD-${next}`;\n"
                        "return [{\n"
                        "  json: {\n"
                        "    is_new: true,\n"
                        "    lead_id, repeat: false, toolCallId,\n"
                        "    timestamp: new Date().toISOString(),\n"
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
                    "responseBody": "={{ { results: [{ toolCallId: $('Decide & generate ID').first().json.toolCallId, result: ('lead_id=' + $('Decide & generate ID').first().json.lead_id + '; repeat=' + $('Decide & generate ID').first().json.repeat) }] } }}",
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

def workflow_check_availability(env: dict) -> dict:
    """Generate candidate 20-min slots Mon-Fri 9-5 AEST, filter against
    calendar events, return up to 5 open slots."""
    return {
        "nodes": [
            {
                "parameters": {
                    "httpMethod": "POST",
                    "path": "check-availability",
                    "responseMode": "responseNode",
                    "options": {}
                },
                "id": "node-webhook",
                "name": "Webhook",
                "type": "n8n-nodes-base.webhook",
                "typeVersion": 2,
                "position": [240, 300],
                "webhookId": "check-availability"
            },
            {
                "parameters": {
                    "jsCode": (
                        "// Parse Vapi tool-call format\n"
                        "const rawBody = $input.first().json.body || {};\n"
                        "const tc = rawBody.message && rawBody.message.toolCallList && rawBody.message.toolCallList[0];\n"
                        "const toolCallId = tc ? tc.id : null;\n"
                        "let body;\n"
                        "if (tc && tc.function && tc.function.arguments) {\n"
                        "  body = typeof tc.function.arguments === 'string'\n"
                        "    ? JSON.parse(tc.function.arguments) : tc.function.arguments;\n"
                        "} else { body = rawBody; }\n"
                        "const fromDate = body.from_date ? new Date(body.from_date) : new Date(Date.now() + 86400000);\n"
                        "fromDate.setUTCHours(0, 0, 0, 0);\n"
                        "const daysAhead = Math.min(body.days_ahead || 14, 30);\n"
                        "const slots = [];\n"
                        "for (let d = 0; d < daysAhead; d++) {\n"
                        "  const day = new Date(fromDate);\n"
                        "  day.setUTCDate(day.getUTCDate() + d);\n"
                        "  // We want AEST weekday (UTC+10, no DST consideration for this MVP).\n"
                        "  // Compute AEST date for the day's UTC midnight + 10h.\n"
                        "  const aestDate = new Date(day.getTime() + 10 * 3600 * 1000);\n"
                        "  const dow = aestDate.getUTCDay();\n"
                        "  if (dow === 0 || dow === 6) continue;  // skip weekends\n"
                        "  // Generate 20-min slots between 09:00 and 17:00 AEST\n"
                        "  for (let hour = 9; hour < 17; hour++) {\n"
                        "    for (let min = 0; min < 60; min += 20) {\n"
                        "      // AEST hour H = UTC hour H-10\n"
                        "      const slotStart = new Date(day);\n"
                        "      slotStart.setUTCHours(hour - 10, min, 0, 0);\n"
                        "      // Skip slots in the past\n"
                        "      if (slotStart.getTime() < Date.now()) continue;\n"
                        "      const slotEnd = new Date(slotStart.getTime() + 20 * 60000);\n"
                        "      slots.push({ start_iso: slotStart.toISOString(), end_iso: slotEnd.toISOString() });\n"
                        "    }\n"
                        "  }\n"
                        "}\n"
                        "// Compute window for calendar query\n"
                        "const queryFrom = slots.length ? slots[0].start_iso : new Date().toISOString();\n"
                        "const queryTo = slots.length ? slots[slots.length - 1].end_iso : new Date(Date.now() + 30 * 86400000).toISOString();\n"
                        "return [{ json: { slots, queryFrom, queryTo, toolCallId, daysAhead } }];"
                    )
                },
                "id": "node-gen-slots",
                "name": "Generate slots",
                "type": "n8n-nodes-base.code",
                "typeVersion": 2,
                "position": [460, 300]
            },
            {
                "parameters": {
                    "operation": "getAll",
                    "calendar": {"__rl": True, "value": "primary", "mode": "list", "cachedResultName": "primary"},
                    "returnAll": True,
                    "options": {
                        "timeMin": "={{ $json.queryFrom }}",
                        "timeMax": "={{ $json.queryTo }}",
                        "singleEvents": True
                    }
                },
                "id": "node-cal-events",
                "name": "Get calendar events",
                "type": "n8n-nodes-base.googleCalendar",
                "typeVersion": 1.3,
                "position": [680, 300],
                "alwaysOutputData": True,
                "credentials": {
                    "googleCalendarOAuth2Api": {
                        "id": env["N8N_CRED_GOOGLE_CALENDAR"],
                        "name": "Google Calendar account"
                    }
                }
            },
            {
                "parameters": {
                    "jsCode": (
                        "const slotsCtx = $('Generate slots').first().json;\n"
                        "const slots = slotsCtx.slots || [];\n"
                        "const events = $input.all().map(i => i.json).filter(e => e && (e.start || e.id));\n\n"
                        "function fmt(iso) {\n"
                        "  const d = new Date(iso);\n"
                        "  const opts = { weekday:'long', month:'long', day:'numeric', hour:'numeric', minute:'2-digit', timeZone:'Australia/Sydney' };\n"
                        "  return new Intl.DateTimeFormat('en-AU', opts).format(d) + ' AEST';\n"
                        "}\n\n"
                        "const free = slots.filter(s => {\n"
                        "  const sStart = new Date(s.start_iso).getTime();\n"
                        "  const sEnd = new Date(s.end_iso).getTime();\n"
                        "  return !events.some(e => {\n"
                        "    const eStartIso = (e.start && (e.start.dateTime || e.start.date)) || e.start_dateTime || null;\n"
                        "    const eEndIso = (e.end && (e.end.dateTime || e.end.date)) || e.end_dateTime || null;\n"
                        "    if (!eStartIso || !eEndIso) return false;\n"
                        "    const eStart = new Date(eStartIso).getTime();\n"
                        "    const eEnd = new Date(eEndIso).getTime();\n"
                        "    return eStart < sEnd && eEnd > sStart;\n"
                        "  });\n"
                        "}).slice(0, 5);\n\n"
                        "const toolCallId = $('Generate slots').first().json.toolCallId;\n"
                        "const daysAhead = $('Generate slots').first().json.daysAhead;\n"
                        "function fmtTime(iso) {\n"
                        "  return new Intl.DateTimeFormat('en-AU', { hour:'numeric', minute:'2-digit', timeZone:'Australia/Sydney' }).format(new Date(iso));\n"
                        "}\n"
                        "function fmtDay(iso) {\n"
                        "  return new Intl.DateTimeFormat('en-AU', { weekday:'long', month:'short', day:'numeric', timeZone:'Australia/Sydney' }).format(new Date(iso));\n"
                        "}\n"
                        "// MODE A: single-day mode — return up to 4 slots spread (morning, mid, afternoon)\n"
                        "if (daysAhead <= 1) {\n"
                        "  const targetDayKey = free.length ? fmtDay(free[0].start_iso) : null;\n"
                        "  const sameDay = free.filter(s => fmtDay(s.start_iso) === targetDayKey);\n"
                        "  // Pick spread: 9am, 11am, 1pm, 3pm-ish — first available slot in each 2hr block\n"
                        "  const buckets = [9, 11, 13, 15];\n"
                        "  const picked = [];\n"
                        "  for (const bh of buckets) {\n"
                        "    const slot = sameDay.find(s => {\n"
                        "      const h = (new Date(s.start_iso).getUTCHours() + 10) % 24;\n"
                        "      return h >= bh && h < bh + 2 && !picked.some(p => p.start_iso === s.start_iso);\n"
                        "    });\n"
                        "    if (slot) picked.push(slot);\n"
                        "  }\n"
                        "  const slotsOut = picked.map(s => ({ iso: s.start_iso, human: fmt(s.start_iso) }));\n"
                        "  const resultStr = slotsOut.length\n"
                        "    ? `Slots available on ${fmtDay(slotsOut[0].iso)}: ` + slotsOut.map(s => `${fmtTime(s.iso)} (iso=${s.iso})`).join(', ') + '. Offer 2 of these first; mention there are more times if needed.'\n"
                        "    : `No slots available on the requested day. Suggest checking other days.`;\n"
                        "  return [{ json: { slots: slotsOut, toolCallId, resultStr, mode: 'same_day' } }];\n"
                        "}\n"
                        "// MODE B: multi-day mode — return list of days with availability (1 sample slot per day)\n"
                        "const byDay = {};\n"
                        "for (const s of free) {\n"
                        "  const dayKey = fmtDay(s.start_iso);\n"
                        "  if (!byDay[dayKey]) byDay[dayKey] = s;\n"
                        "}\n"
                        "const dayList = Object.entries(byDay).slice(0, 5).map(([day, slot]) => ({\n"
                        "  day,\n"
                        "  iso: slot.start_iso,\n"
                        "  human: fmt(slot.start_iso)\n"
                        "}));\n"
                        "const resultStr = dayList.length\n"
                        "  ? `Days with availability: ` + dayList.map(d => `${d.day}`).join(', ') + `. Offer 2-3 of these to the caller and ask which day works best — once they pick, call check_availability again with that specific date and days_ahead=1.`\n"
                        "  : 'No availability in the requested window.';\n"
                        "return [{ json: { slots: dayList, toolCallId, resultStr, mode: 'multi_day' } }];"
                    )
                },
                "id": "node-filter",
                "name": "Filter free slots",
                "type": "n8n-nodes-base.code",
                "typeVersion": 2,
                "position": [900, 300]
            },
            {
                "parameters": {
                    "respondWith": "json",
                    "responseBody": "={{ { results: [{ toolCallId: $json.toolCallId, result: $json.resultStr }] } }}",
                    "options": {}
                },
                "id": "node-respond",
                "name": "Respond",
                "type": "n8n-nodes-base.respondToWebhook",
                "typeVersion": 1.1,
                "position": [1120, 300]
            }
        ],
        "connections": {
            "Webhook": {"main": [[{"node": "Generate slots", "type": "main", "index": 0}]]},
            "Generate slots": {"main": [[{"node": "Get calendar events", "type": "main", "index": 0}]]},
            "Get calendar events": {"main": [[{"node": "Filter free slots", "type": "main", "index": 0}]]},
            "Filter free slots": {"main": [[{"node": "Respond", "type": "main", "index": 0}]]}
        }
    }


def workflow_book_meeting(env: dict) -> dict:
    """Concurrent-slot guard → create calendar event → update leads sheet → 2 SMS → respond."""
    return {
        "nodes": [
            {
                "parameters": {
                    "httpMethod": "POST",
                    "path": "book-meeting",
                    "responseMode": "responseNode",
                    "options": {}
                },
                "id": "node-webhook",
                "name": "Webhook",
                "type": "n8n-nodes-base.webhook",
                "typeVersion": 2,
                "position": [240, 300],
                "webhookId": "book-meeting"
            },
            {
                "parameters": {
                    "jsCode": (
                        "// Parse Vapi tool-call format\n"
                        "const rawBody = $input.first().json.body || {};\n"
                        "const tc = rawBody.message && rawBody.message.toolCallList && rawBody.message.toolCallList[0];\n"
                        "const toolCallId = tc ? tc.id : null;\n"
                        "let body;\n"
                        "if (tc && tc.function && tc.function.arguments) {\n"
                        "  body = typeof tc.function.arguments === 'string'\n"
                        "    ? JSON.parse(tc.function.arguments) : tc.function.arguments;\n"
                        "} else { body = rawBody; }\n"
                        "// Vapi caller number fallback\n"
                        "if (!body.caller_phone && rawBody.message && rawBody.message.customer) {\n"
                        "  body.caller_phone = rawBody.message.customer.number;\n"
                        "}\n"
                        "const slotIso = body.slot_iso;\n"
                        "if (!slotIso || !body.lead_id || !body.caller_phone) {\n"
                        "  throw new Error('Missing required fields: slot_iso, lead_id, caller_phone');\n"
                        "}\n"
                        "const slotEnd = new Date(new Date(slotIso).getTime() + 20 * 60000).toISOString();\n"
                        "function normPhone(p) {\n"
                        "  if (p === null || p === undefined) return '';\n"
                        "  let s = String(p).replace(/[^0-9+]/g, '');\n"
                        "  if (s.startsWith('+')) return s;\n"
                        "  if (s.startsWith('61')) return '+' + s;\n"
                        "  if (s.startsWith('0')) return '+61' + s.slice(1);\n"
                        "  return '+' + s;\n"
                        "}\n"
                        "const phone = normPhone(body.caller_phone);\n"
                        "const opts = { weekday:'long', month:'long', day:'numeric', hour:'numeric', minute:'2-digit', timeZone:'Australia/Sydney' };\n"
                        "const slotHuman = new Intl.DateTimeFormat('en-AU', opts).format(new Date(slotIso)) + ' AEST';\n"
                        "return [{ json: {\n"
                        "  toolCallId,\n"
                        "  lead_id: body.lead_id,\n"
                        "  slot_iso: slotIso,\n"
                        "  slot_end_iso: slotEnd,\n"
                        "  slot_human: slotHuman,\n"
                        "  caller_phone: phone,\n"
                        "  name: body.name || '',\n"
                        "  business_name: body.business_name || '',\n"
                        "  trade: body.trade || '',\n"
                        "  suburb: body.suburb || ''\n"
                        "}}];"
                    )
                },
                "id": "node-prep",
                "name": "Prep + format",
                "type": "n8n-nodes-base.code",
                "typeVersion": 2,
                "position": [460, 300]
            },
            {
                "parameters": {
                    "operation": "getAll",
                    "calendar": {"__rl": True, "value": "primary", "mode": "list", "cachedResultName": "primary"},
                    "returnAll": True,
                    "options": {
                        "timeMin": "={{ $json.slot_iso }}",
                        "timeMax": "={{ $json.slot_end_iso }}",
                        "singleEvents": True
                    }
                },
                "id": "node-race-check",
                "name": "Slot race guard",
                "type": "n8n-nodes-base.googleCalendar",
                "typeVersion": 1.3,
                "position": [680, 300],
                "alwaysOutputData": True,
                "credentials": {
                    "googleCalendarOAuth2Api": {
                        "id": env["N8N_CRED_GOOGLE_CALENDAR"],
                        "name": "Google Calendar account"
                    }
                }
            },
            {
                "parameters": {
                    "jsCode": (
                        "const ctx = $('Prep + format').first().json;\n"
                        "const events = $input.all().map(i => i.json).filter(e => e && e.id);\n"
                        "const slotStart = new Date(ctx.slot_iso).getTime();\n"
                        "const slotEnd = new Date(ctx.slot_end_iso).getTime();\n"
                        "// Strict overlap check at JS level — Calendar node's timeMin/timeMax\n"
                        "// can over-return; we filter precisely here.\n"
                        "const conflicts = events.filter(e => {\n"
                        "  const eStartIso = (e.start && (e.start.dateTime || e.start.date)) || null;\n"
                        "  const eEndIso = (e.end && (e.end.dateTime || e.end.date)) || null;\n"
                        "  if (!eStartIso || !eEndIso) return false;\n"
                        "  const eStart = new Date(eStartIso).getTime();\n"
                        "  const eEnd = new Date(eEndIso).getTime();\n"
                        "  return eStart < slotEnd && eEnd > slotStart;\n"
                        "});\n"
                        "return [{ json: { ...ctx, slot_taken: conflicts.length > 0 } }];"
                    )
                },
                "id": "node-eval",
                "name": "Evaluate conflicts",
                "type": "n8n-nodes-base.code",
                "typeVersion": 2,
                "position": [900, 300]
            },
            {
                "parameters": {
                    "conditions": {
                        "options": {"caseSensitive": True, "typeValidation": "strict"},
                        "conditions": [{
                            "leftValue": "={{ $json.slot_taken }}",
                            "rightValue": False,
                            "operator": {"type": "boolean", "operation": "equals"}
                        }],
                        "combinator": "and"
                    },
                    "options": {}
                },
                "id": "node-if-clear",
                "name": "Slot clear?",
                "type": "n8n-nodes-base.if",
                "typeVersion": 2,
                "position": [1120, 300]
            },
            {
                "parameters": {
                    "operation": "create",
                    "calendar": {"__rl": True, "value": "primary", "mode": "list", "cachedResultName": "primary"},
                    "start": "={{ $json.slot_iso }}",
                    "end": "={{ $json.slot_end_iso }}",
                    "additionalFields": {
                        "summary": "=CallCover demo — {{ $json.name }} ({{ $json.business_name }})",
                        "description": "=Lead ID: {{ $json.lead_id }}\nTrade: {{ $json.trade }}\nSuburb: {{ $json.suburb }}\nCaller mobile: {{ $json.caller_phone }}",
                        "conferenceDataUi": {
                            "conferenceDataValues": {
                                "createRequest": True,
                                "conferenceType": "hangoutsMeet"
                            }
                        }
                    }
                },
                "id": "node-create-event",
                "name": "Create calendar event",
                "type": "n8n-nodes-base.googleCalendar",
                "typeVersion": 1.3,
                "position": [1340, 200],
                "credentials": {
                    "googleCalendarOAuth2Api": {
                        "id": env["N8N_CRED_GOOGLE_CALENDAR"],
                        "name": "Google Calendar account"
                    }
                }
            },
            {
                "parameters": {
                    "operation": "appendOrUpdate",
                    "documentId": {"__rl": True, "value": env["GOOGLE_SHEET_ID"], "mode": "id"},
                    "sheetName": {"__rl": True, "value": "leads", "mode": "name"},
                    "columns": {
                        "mappingMode": "defineBelow",
                        "value": {
                            "lead_id": "={{ $('Prep + format').first().json.lead_id }}",
                            "status": "booked",
                            "booking_slot": "={{ $('Prep + format').first().json.slot_iso }}",
                            "calendar_event_id": "={{ $json.id }}"
                        },
                        "matchingColumns": ["lead_id"],
                        "schema": [
                            {"id": "lead_id", "displayName": "lead_id", "required": False, "defaultMatch": True, "display": True, "type": "string", "canBeUsedToMatch": True},
                            {"id": "timestamp", "displayName": "timestamp", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True},
                            {"id": "caller_phone", "displayName": "caller_phone", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True},
                            {"id": "name", "displayName": "name", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True},
                            {"id": "business_name", "displayName": "business_name", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True},
                            {"id": "trade", "displayName": "trade", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True},
                            {"id": "suburb", "displayName": "suburb", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True},
                            {"id": "status", "displayName": "status", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True},
                            {"id": "booking_slot", "displayName": "booking_slot", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True},
                            {"id": "calendar_event_id", "displayName": "calendar_event_id", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True},
                            {"id": "reminder_sent", "displayName": "reminder_sent", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True},
                            {"id": "notes", "displayName": "notes", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True}
                        ],
                        "attemptToConvertTypes": False,
                        "convertFieldsToString": False
                    },
                    "options": {}
                },
                "id": "node-update-sheet",
                "name": "Update leads sheet",
                "type": "n8n-nodes-base.googleSheets",
                "typeVersion": 4.5,
                "position": [1560, 200],
                "credentials": {
                    "googleSheetsOAuth2Api": {
                        "id": env["N8N_CRED_GOOGLE_SHEETS"],
                        "name": "Google Sheets account"
                    }
                }
            },
            {
                "parameters": {
                    "method": "POST",
                    "url": "https://api.mobilemessage.com.au/v1/messages",
                    "authentication": "genericCredentialType",
                    "genericAuthType": "httpBasicAuth",
                    "sendHeaders": True,
                    "headerParameters": {"parameters": [{"name": "Content-Type", "value": "application/json"}]},
                    "sendBody": True,
                    "specifyBody": "json",
                    "jsonBody": (
                        "={\n"
                        "  \"messages\": [{\n"
                        "    \"to\": \"{{ $('Prep + format').first().json.caller_phone }}\",\n"
                        "    \"message\": \"Hi {{ $('Prep + format').first().json.name }}, your CallCover demo is booked for {{ $('Prep + format').first().json.slot_human }}. Vyas will call this number then. Reply CANCEL or email vyas@callcover.com.au to reschedule.\",\n"
                        "    \"sender\": \"" + env["MOBILEMESSAGE_SENDER"] + "\"\n"
                        "  }]\n"
                        "}"
                    ),
                    "options": {}
                },
                "id": "node-sms-caller",
                "name": "SMS caller",
                "type": "n8n-nodes-base.httpRequest",
                "typeVersion": 4.2,
                "position": [1780, 200],
                "credentials": {
                    "httpBasicAuth": {
                        "id": env["N8N_CRED_MOBILEMESSAGE"],
                        "name": "MobileMessage"
                    }
                }
            },
            {
                "parameters": {
                    "method": "POST",
                    "url": "https://api.mobilemessage.com.au/v1/messages",
                    "authentication": "genericCredentialType",
                    "genericAuthType": "httpBasicAuth",
                    "sendHeaders": True,
                    "headerParameters": {"parameters": [{"name": "Content-Type", "value": "application/json"}]},
                    "sendBody": True,
                    "specifyBody": "json",
                    "jsonBody": (
                        "={\n"
                        "  \"messages\": [{\n"
                        "    \"to\": \"" + env["VYAS_MOBILE"] + "\",\n"
                        "    \"message\": \"NEW BOOKING: {{ $('Prep + format').first().json.name }} ({{ $('Prep + format').first().json.trade }}, {{ $('Prep + format').first().json.business_name }}, {{ $('Prep + format').first().json.suburb }}). {{ $('Prep + format').first().json.slot_human }}. Mobile: {{ $('Prep + format').first().json.caller_phone }}.\",\n"
                        "    \"sender\": \"" + env["MOBILEMESSAGE_SENDER"] + "\"\n"
                        "  }]\n"
                        "}"
                    ),
                    "options": {}
                },
                "id": "node-sms-vyas",
                "name": "SMS Vyas",
                "type": "n8n-nodes-base.httpRequest",
                "typeVersion": 4.2,
                "position": [2000, 200],
                "credentials": {
                    "httpBasicAuth": {
                        "id": env["N8N_CRED_MOBILEMESSAGE"],
                        "name": "MobileMessage"
                    }
                }
            },
            {
                "parameters": {
                    "respondWith": "json",
                    "responseBody": "={{ { results: [{ toolCallId: $('Prep + format').first().json.toolCallId, result: ('booked: calendar_event_id=' + $('Create calendar event').first().json.id + '. SMS sent to caller and to specialist.') }] } }}",
                    "options": {}
                },
                "id": "node-respond-success",
                "name": "Respond success",
                "type": "n8n-nodes-base.respondToWebhook",
                "typeVersion": 1.1,
                "position": [2220, 200]
            },
            {
                "parameters": {
                    "respondWith": "json",
                    "responseBody": "={{ { results: [{ toolCallId: $('Prep + format').first().json.toolCallId, result: 'slot_taken: another caller booked this slot just now. Please offer different slots.' }] } }}",
                    "options": {}
                },
                "id": "node-respond-taken",
                "name": "Respond slot taken",
                "type": "n8n-nodes-base.respondToWebhook",
                "typeVersion": 1.1,
                "position": [1340, 420]
            }
        ],
        "connections": {
            "Webhook": {"main": [[{"node": "Prep + format", "type": "main", "index": 0}]]},
            "Prep + format": {"main": [[{"node": "Slot race guard", "type": "main", "index": 0}]]},
            "Slot race guard": {"main": [[{"node": "Evaluate conflicts", "type": "main", "index": 0}]]},
            "Evaluate conflicts": {"main": [[{"node": "Slot clear?", "type": "main", "index": 0}]]},
            "Slot clear?": {"main": [
                [{"node": "Create calendar event", "type": "main", "index": 0}],
                [{"node": "Respond slot taken", "type": "main", "index": 0}]
            ]},
            "Create calendar event": {"main": [[{"node": "Update leads sheet", "type": "main", "index": 0}]]},
            "Update leads sheet": {"main": [[{"node": "SMS caller", "type": "main", "index": 0}]]},
            "SMS caller": {"main": [[{"node": "SMS Vyas", "type": "main", "index": 0}]]},
            "SMS Vyas": {"main": [[{"node": "Respond success", "type": "main", "index": 0}]]}
        }
    }


def workflow_end_of_call_report(env: dict) -> dict:
    """Vapi server webhook → parse end-of-call payload → append to call_log sheet."""
    return {
        "nodes": [
            {
                "parameters": {
                    "httpMethod": "POST",
                    "path": "end-of-call-report",
                    "responseMode": "responseNode",
                    "options": {}
                },
                "id": "node-webhook",
                "name": "Webhook",
                "type": "n8n-nodes-base.webhook",
                "typeVersion": 2,
                "position": [240, 300],
                "webhookId": "end-of-call-report"
            },
            {
                "parameters": {
                    "jsCode": (
                        "const payload = $input.first().json.body || {};\n"
                        "const msg = payload.message || {};\n"
                        "const call = msg.call || {};\n"
                        "const analysis = msg.analysis || {};\n"
                        "const sd = analysis.structuredData || {};\n"
                        "const callerNumber = (msg.customer && msg.customer.number) || '';\n"
                        "// Normalize phone\n"
                        "function norm(p) {\n"
                        "  if (!p) return '';\n"
                        "  let s = String(p).replace(/[^0-9+]/g, '');\n"
                        "  if (s.startsWith('+')) return s;\n"
                        "  if (s.startsWith('61')) return '+' + s;\n"
                        "  if (s.startsWith('0')) return '+61' + s.slice(1);\n"
                        "  return '+' + s;\n"
                        "}\n"
                        "return [{ json: {\n"
                        "  call_id: call.id || msg.id || 'unknown-' + Date.now(),\n"
                        "  timestamp: call.startedAt || msg.startedAt || new Date().toISOString(),\n"
                        "  caller_phone: \"'\" + norm(callerNumber),  // text-format prefix\n"
                        "  duration_sec: msg.durationSeconds || msg.duration || 0,\n"
                        "  summary: analysis.summary || '',\n"
                        "  outcome: sd.outcome || 'UNKNOWN',\n"
                        "  lead_id: sd.lead_id || '',\n"
                        "  transcript_url: msg.recordingUrl || msg.stereoRecordingUrl || ''\n"
                        "}}];"
                    )
                },
                "id": "node-parse",
                "name": "Parse Vapi payload",
                "type": "n8n-nodes-base.code",
                "typeVersion": 2,
                "position": [460, 300]
            },
            {
                "parameters": {
                    "operation": "append",
                    "documentId": {"__rl": True, "value": env["GOOGLE_SHEET_ID"], "mode": "id"},
                    "sheetName": {"__rl": True, "value": "call_log", "mode": "name"},
                    "columns": {
                        "mappingMode": "defineBelow",
                        "value": {
                            "call_id": "={{ $json.call_id }}",
                            "timestamp": "={{ $json.timestamp }}",
                            "caller_phone": "={{ $json.caller_phone }}",
                            "duration_sec": "={{ $json.duration_sec }}",
                            "summary": "={{ $json.summary }}",
                            "outcome": "={{ $json.outcome }}",
                            "lead_id": "={{ $json.lead_id }}",
                            "transcript_url": "={{ $json.transcript_url }}"
                        },
                        "matchingColumns": [],
                        "schema": [
                            {"id": "call_id", "displayName": "call_id", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True},
                            {"id": "timestamp", "displayName": "timestamp", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True},
                            {"id": "caller_phone", "displayName": "caller_phone", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True},
                            {"id": "duration_sec", "displayName": "duration_sec", "required": False, "defaultMatch": False, "display": True, "type": "number", "canBeUsedToMatch": True},
                            {"id": "summary", "displayName": "summary", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True},
                            {"id": "outcome", "displayName": "outcome", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True},
                            {"id": "lead_id", "displayName": "lead_id", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True},
                            {"id": "transcript_url", "displayName": "transcript_url", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True}
                        ]
                    },
                    "options": {}
                },
                "id": "node-append",
                "name": "Append call log",
                "type": "n8n-nodes-base.googleSheets",
                "typeVersion": 4.5,
                "position": [680, 300],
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
                    "responseBody": "={{ { received: true } }}",
                    "options": {}
                },
                "id": "node-respond",
                "name": "Respond",
                "type": "n8n-nodes-base.respondToWebhook",
                "typeVersion": 1.1,
                "position": [900, 300]
            }
        ],
        "connections": {
            "Webhook": {"main": [[{"node": "Parse Vapi payload", "type": "main", "index": 0}]]},
            "Parse Vapi payload": {"main": [[{"node": "Append call log", "type": "main", "index": 0}]]},
            "Append call log": {"main": [[{"node": "Respond", "type": "main", "index": 0}]]}
        }
    }


def workflow_reminder_sms(env: dict) -> dict:
    """Cron every 15 min: find demos in ~2h, SMS the caller, mark reminder_sent=TRUE."""
    return {
        "nodes": [
            {
                "parameters": {
                    "rule": {"interval": [{"field": "minutes", "minutesInterval": 15}]}
                },
                "id": "node-cron",
                "name": "Every 15 min",
                "type": "n8n-nodes-base.scheduleTrigger",
                "typeVersion": 1.2,
                "position": [240, 300]
            },
            {
                "parameters": {
                    "jsCode": (
                        "const now = Date.now();\n"
                        "const fromIso = new Date(now + 1.75 * 3600 * 1000).toISOString();\n"
                        "const toIso = new Date(now + 2.25 * 3600 * 1000).toISOString();\n"
                        "return [{ json: { fromIso, toIso } }];"
                    )
                },
                "id": "node-window",
                "name": "Calc T-2h window",
                "type": "n8n-nodes-base.code",
                "typeVersion": 2,
                "position": [460, 300]
            },
            {
                "parameters": {
                    "operation": "getAll",
                    "calendar": {"__rl": True, "value": "primary", "mode": "list", "cachedResultName": "primary"},
                    "returnAll": True,
                    "options": {
                        "timeMin": "={{ $json.fromIso }}",
                        "timeMax": "={{ $json.toIso }}",
                        "singleEvents": True
                    }
                },
                "id": "node-cal",
                "name": "Get upcoming events",
                "type": "n8n-nodes-base.googleCalendar",
                "typeVersion": 1.3,
                "position": [680, 300],
                "alwaysOutputData": True,
                "credentials": {
                    "googleCalendarOAuth2Api": {
                        "id": env["N8N_CRED_GOOGLE_CALENDAR"],
                        "name": "Google Calendar account"
                    }
                }
            },
            {
                "parameters": {
                    "documentId": {"__rl": True, "value": env["GOOGLE_SHEET_ID"], "mode": "id"},
                    "sheetName": {"__rl": True, "value": "leads", "mode": "name"},
                    "options": {}
                },
                "id": "node-leads",
                "name": "Read leads",
                "type": "n8n-nodes-base.googleSheets",
                "typeVersion": 4.5,
                "position": [680, 480],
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
                        "const window = $('Calc T-2h window').first().json;\n"
                        "const events = $('Get upcoming events').all().map(i => i.json).filter(e => e && e.id);\n"
                        "const leads = $('Read leads').all().map(i => i.json).filter(r => r && r.lead_id);\n"
                        "const fromMs = new Date(window.fromIso).getTime();\n"
                        "const toMs = new Date(window.toIso).getTime();\n"
                        "function fmt(iso) {\n"
                        "  const d = new Date(iso);\n"
                        "  const opts = { weekday:'long', month:'long', day:'numeric', hour:'numeric', minute:'2-digit', timeZone:'Australia/Sydney' };\n"
                        "  return new Intl.DateTimeFormat('en-AU', opts).format(d) + ' AEST';\n"
                        "}\n"
                        "function digits(p) { return String(p || '').replace(/[^0-9]/g, ''); }\n"
                        "const tasks = [];\n"
                        "for (const ev of events) {\n"
                        "  if (!(ev.summary || '').startsWith('CallCover demo')) continue;\n"
                        "  const eventStartIso = (ev.start && (ev.start.dateTime || ev.start.date)) || null;\n"
                        "  if (!eventStartIso) continue;\n"
                        "  const eventStartMs = new Date(eventStartIso).getTime();\n"
                        "  if (eventStartMs < fromMs || eventStartMs > toMs) continue;\n"
                        "  const lead = leads.find(l => l.calendar_event_id === ev.id);\n"
                        "  if (!lead) continue;\n"
                        "  if (String(lead.reminder_sent).toUpperCase() === 'TRUE') continue;\n"
                        "  tasks.push({\n"
                        "    lead_id: lead.lead_id,\n"
                        "    caller_phone: '+' + digits(lead.caller_phone),\n"
                        "    name: lead.name || '',\n"
                        "    slot_human: fmt(eventStartIso)\n"
                        "  });\n"
                        "}\n"
                        "if (tasks.length === 0) return [];\n"
                        "return tasks.map(t => ({ json: t }));"
                    )
                },
                "id": "node-build-tasks",
                "name": "Build reminder tasks",
                "type": "n8n-nodes-base.code",
                "typeVersion": 2,
                "position": [900, 380]
            },
            {
                "parameters": {
                    "method": "POST",
                    "url": "https://api.mobilemessage.com.au/v1/messages",
                    "authentication": "genericCredentialType",
                    "genericAuthType": "httpBasicAuth",
                    "sendHeaders": True,
                    "headerParameters": {"parameters": [{"name": "Content-Type", "value": "application/json"}]},
                    "sendBody": True,
                    "specifyBody": "json",
                    "jsonBody": (
                        "={\n"
                        "  \"messages\": [{\n"
                        "    \"to\": \"{{ $json.caller_phone }}\",\n"
                        "    \"message\": \"Reminder: your CallCover demo with Vyas is at {{ $json.slot_human }} (in about 2 hours). Reply C to confirm or R to reschedule.\",\n"
                        "    \"sender\": \"" + env["MOBILEMESSAGE_SENDER"] + "\"\n"
                        "  }]\n"
                        "}"
                    ),
                    "options": {}
                },
                "id": "node-sms",
                "name": "Send reminder SMS",
                "type": "n8n-nodes-base.httpRequest",
                "typeVersion": 4.2,
                "position": [1120, 380],
                "credentials": {
                    "httpBasicAuth": {
                        "id": env["N8N_CRED_MOBILEMESSAGE"],
                        "name": "MobileMessage"
                    }
                }
            },
            {
                "parameters": {
                    "operation": "appendOrUpdate",
                    "documentId": {"__rl": True, "value": env["GOOGLE_SHEET_ID"], "mode": "id"},
                    "sheetName": {"__rl": True, "value": "leads", "mode": "name"},
                    "columns": {
                        "mappingMode": "defineBelow",
                        "value": {
                            "lead_id": "={{ $('Build reminder tasks').item.json.lead_id }}",
                            "reminder_sent": "TRUE"
                        },
                        "matchingColumns": ["lead_id"],
                        "schema": [
                            {"id": "lead_id", "displayName": "lead_id", "required": False, "defaultMatch": True, "display": True, "type": "string", "canBeUsedToMatch": True},
                            {"id": "reminder_sent", "displayName": "reminder_sent", "required": False, "defaultMatch": False, "display": True, "type": "string", "canBeUsedToMatch": True}
                        ],
                        "attemptToConvertTypes": False,
                        "convertFieldsToString": False
                    },
                    "options": {}
                },
                "id": "node-mark",
                "name": "Mark reminder_sent",
                "type": "n8n-nodes-base.googleSheets",
                "typeVersion": 4.5,
                "position": [1340, 380],
                "credentials": {
                    "googleSheetsOAuth2Api": {
                        "id": env["N8N_CRED_GOOGLE_SHEETS"],
                        "name": "Google Sheets account"
                    }
                }
            }
        ],
        "connections": {
            "Every 15 min": {"main": [[{"node": "Calc T-2h window", "type": "main", "index": 0}]]},
            "Calc T-2h window": {"main": [[
                {"node": "Get upcoming events", "type": "main", "index": 0},
                {"node": "Read leads", "type": "main", "index": 0}
            ]]},
            "Get upcoming events": {"main": [[{"node": "Build reminder tasks", "type": "main", "index": 0}]]},
            "Read leads": {"main": [[{"node": "Build reminder tasks", "type": "main", "index": 0}]]},
            "Build reminder tasks": {"main": [[{"node": "Send reminder SMS", "type": "main", "index": 0}]]},
            "Send reminder SMS": {"main": [[{"node": "Mark reminder_sent", "type": "main", "index": 0}]]}
        }
    }


def workflow_mcp_server(env: dict) -> dict:
    """MCP Server Trigger exposes the 3 caller-facing tools (log_lead, check_availability,
    book_meeting) to Vapi via SSE. end_of_call_report is a server webhook (not MCP);
    reminder_sms is a cron (not MCP)."""
    log_lead_id = env.get("N8N_WF_LOG_LEAD")
    check_id = env.get("N8N_WF_CHECK_AVAILABILITY")
    book_id = env.get("N8N_WF_BOOK_MEETING")
    if not (log_lead_id and check_id and book_id):
        sys.exit("ERROR: workflow IDs missing — build the 3 caller-facing workflows first.")

    return {
        "nodes": [
            {
                "parameters": {
                    "path": "callcover-mcp"
                },
                "id": "node-mcp-trigger",
                "name": "MCP Server Trigger",
                "type": "@n8n/n8n-nodes-langchain.mcpTrigger",
                "typeVersion": 2,
                "position": [240, 300]
            },
            {
                "parameters": {
                    "description": "Log a new caller lead. Use this AFTER you've captured the caller's name, business name, trade type, and suburb. Returns lead_id (LEAD-XXX format) and a repeat flag indicating whether this caller has called before.",
                    "workflowId": {"__rl": True, "value": log_lead_id, "mode": "id"},
                    "workflowInputs": {
                        "value": {
                            "caller_phone": "={{ $fromAI('caller_phone', 'Caller phone number in any format', 'string') }}",
                            "name": "={{ $fromAI('name', 'Caller first name', 'string') }}",
                            "business_name": "={{ $fromAI('business_name', 'Business name', 'string') }}",
                            "trade": "={{ $fromAI('trade', 'Trade type: plumber, electrician, HVAC, or other', 'string') }}",
                            "suburb": "={{ $fromAI('suburb', 'Suburb / area name', 'string') }}"
                        },
                        "schema": [
                            {"id": "caller_phone", "displayName": "caller_phone", "required": True, "type": "string"},
                            {"id": "name", "displayName": "name", "required": True, "type": "string"},
                            {"id": "business_name", "displayName": "business_name", "required": True, "type": "string"},
                            {"id": "trade", "displayName": "trade", "required": True, "type": "string"},
                            {"id": "suburb", "displayName": "suburb", "required": True, "type": "string"}
                        ],
                        "mappingMode": "defineBelow",
                        "matchingColumns": []
                    }
                },
                "id": "tool-log-lead",
                "name": "log_lead",
                "type": "@n8n/n8n-nodes-langchain.toolWorkflow",
                "typeVersion": 2.2,
                "position": [460, 200]
            },
            {
                "parameters": {
                    "description": "Get the next 5 open 20-minute slots in Vyas's calendar for a CallCover demo. Call this when the caller has agreed to book a demo. Returns slots array with iso (machine format) and human (readable) for each slot. Optional from_date (default: tomorrow) and days_ahead (default: 14, max 30) - use days_ahead to extend the search if all initial slots are rejected.",
                    "workflowId": {"__rl": True, "value": check_id, "mode": "id"},
                    "workflowInputs": {
                        "value": {
                            "from_date": "={{ $fromAI('from_date', 'Optional ISO date (YYYY-MM-DD) to start search from. Default tomorrow.', 'string') }}",
                            "days_ahead": "={{ $fromAI('days_ahead', 'Optional number of days to search ahead. Default 14, max 30.', 'number') }}"
                        },
                        "schema": [
                            {"id": "from_date", "displayName": "from_date", "required": False, "type": "string"},
                            {"id": "days_ahead", "displayName": "days_ahead", "required": False, "type": "number"}
                        ],
                        "mappingMode": "defineBelow",
                        "matchingColumns": []
                    }
                },
                "id": "tool-check-avail",
                "name": "check_availability",
                "type": "@n8n/n8n-nodes-langchain.toolWorkflow",
                "typeVersion": 2.2,
                "position": [460, 300]
            },
            {
                "parameters": {
                    "description": "Book a CallCover demo into Vyas's calendar and send confirmation SMS. Call this AFTER reading back the slot to the caller and they have confirmed. Requires lead_id (from log_lead), slot_iso (from check_availability slots[].iso), caller_phone, name, and business_name. Returns success: true with calendar_event_id, OR success: false with reason: 'slot_taken' if another booking grabbed the slot in the meantime.",
                    "workflowId": {"__rl": True, "value": book_id, "mode": "id"},
                    "workflowInputs": {
                        "value": {
                            "lead_id": "={{ $fromAI('lead_id', 'The LEAD-XXX id returned by log_lead earlier in this call', 'string') }}",
                            "slot_iso": "={{ $fromAI('slot_iso', 'The ISO datetime for the slot (from check_availability slots[].iso)', 'string') }}",
                            "caller_phone": "={{ $fromAI('caller_phone', 'Caller phone number', 'string') }}",
                            "name": "={{ $fromAI('name', 'Caller first name', 'string') }}",
                            "business_name": "={{ $fromAI('business_name', 'Business name', 'string') }}",
                            "trade": "={{ $fromAI('trade', 'Trade type', 'string') }}",
                            "suburb": "={{ $fromAI('suburb', 'Suburb', 'string') }}"
                        },
                        "schema": [
                            {"id": "lead_id", "displayName": "lead_id", "required": True, "type": "string"},
                            {"id": "slot_iso", "displayName": "slot_iso", "required": True, "type": "string"},
                            {"id": "caller_phone", "displayName": "caller_phone", "required": True, "type": "string"},
                            {"id": "name", "displayName": "name", "required": True, "type": "string"},
                            {"id": "business_name", "displayName": "business_name", "required": True, "type": "string"},
                            {"id": "trade", "displayName": "trade", "required": False, "type": "string"},
                            {"id": "suburb", "displayName": "suburb", "required": False, "type": "string"}
                        ],
                        "mappingMode": "defineBelow",
                        "matchingColumns": []
                    }
                },
                "id": "tool-book",
                "name": "book_meeting",
                "type": "@n8n/n8n-nodes-langchain.toolWorkflow",
                "typeVersion": 2.2,
                "position": [460, 400]
            }
        ],
        "connections": {
            "MCP Server Trigger": {
                "ai_tool": [[
                    {"node": "log_lead", "type": "ai_tool", "index": 0},
                    {"node": "check_availability", "type": "ai_tool", "index": 0},
                    {"node": "book_meeting", "type": "ai_tool", "index": 0}
                ]]
            }
        }
    }


# ---------- main ----------
def main():
    env = load_env()
    target = sys.argv[1] if len(sys.argv) > 1 else "all"

    builders = {
        "log_lead": (workflow_log_lead, "N8N_WF_LOG_LEAD", "01-log-lead.json"),
        "check_availability": (workflow_check_availability, "N8N_WF_CHECK_AVAILABILITY", "02-check-availability.json"),
        "book_meeting": (workflow_book_meeting, "N8N_WF_BOOK_MEETING", "03-book-meeting.json"),
        "end_of_call_report": (workflow_end_of_call_report, "N8N_WF_END_OF_CALL", "04-end-of-call-report.json"),
        "reminder_sms": (workflow_reminder_sms, "N8N_WF_REMINDER_SMS", "05-reminder-sms.json"),
        "mcp_server": (workflow_mcp_server, "N8N_WF_MCP_SERVER", "00-mcp-server-trigger.json"),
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
