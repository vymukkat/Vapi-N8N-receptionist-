# CallCover — v1 AI Sales Receptionist Design

**Date:** 2026-04-24
**Owner:** Vyas
**Status:** Draft — awaiting user approval
**Goal:** Ship a working AI voice receptionist that handles inbound calls from Meta ads, qualifies emergency plumbers in NSW + VIC, and books a discovery call into Vyas's calendar. Doubles as the live demo of the product CallCover sells.

---

## 1. Overview

### What we're building

A single Vapi assistant ("Maya") that answers a public AU phone number used in Meta ad creative. Maya:

- Greets the caller with AI disclosure
- Captures lead info (business name, trade, suburb, current call volume)
- Answers questions about CallCover's offer using a knowledge-base PDF (pricing tiers, ROI math, objection handling)
- Books a 20-minute discovery call into Vyas's Google Calendar
- Logs every call (booked or not) to a Google Sheet
- Sends SMS confirmation to caller and notification to Vyas

### Why it's also the demo

CallCover sells AI receptionists to tradies. The bot a tradie calls is itself a working demonstration of what they'd be buying. The call IS the pitch. This forces a **premium voice/model stack** — no corner-cutting.

### v1 ICP

- **Vertical:** Emergency plumbers
- **Geography:** NSW + VIC (Sydney + Melbourne metro priority)
- **Business size:** Solo to ~10-van operations
- **Pain:** Missed after-hours / overflow calls = lost emergency callouts at $400–800 each

### What we're NOT building in v1

- Reschedule / cancel flows (booked customers email Vyas)
- Existing-caller lookup (every caller is treated as new lead)
- Multi-tenant config (one client = Vyas himself)
- Trade software integrations (ServiceM8, Tradify, etc.)
- Outbound calling
- Multilingual support

These are explicitly v2+ scope.

---

## 2. Locked decisions

| Decision | Choice | Reasoning |
|---|---|---|
| Bot name | Maya | Clear on phone, modern, no accent issues |
| Business name | CallCover | Benefit-led, differentiates from competitor `.ai` names, fits the after-hours/coverage positioning |
| Position | Premium 24/7 full coverage for emergency tradies | Higher willingness to pay among busy plumbers; weekly billing matches cashflow |
| Pricing | $300/week + $300 setup, billed weekly via Stripe | "One captured job pays for the week" — clean ROI line |
| v1 niche | Emergency plumbers, NSW + VIC | Highest urgency, clean regulatory environment, ~60% of AU plumbing businesses |
| Voice front-end | Vapi | MCP-native, AU numbers, mature tool calling |
| Backend | n8n with MCP Server Trigger | Fast, deterministic, no second AI brain |
| LLM | GPT-4.1 | Better instruction following than 4 (per Nate Herk's testing) |
| TTS | ElevenLabs (premium tier) | Voice quality is the product demo — non-negotiable |
| STT | Deepgram | Standard pairing, ~$0.01/min |
| Calendar | Google Calendar (Vyas's personal) | Single-user v1 |
| CRM / lead log | Google Sheet | No SaaS dependency, free, easy export |
| SMS | MobileMessage AU | Native n8n node, ~$0.02 AUD/SMS, no A2P registration |
| Hosting (n8n) | n8n Cloud trial → migrate to self-hosted (Hetzner ~$5 USD/mo) once stable | Avoid infra debugging during build |

---

## 3. Architecture

```
                    [Meta ad → AU phone number on Vapi]
                                │
                                ▼
                   ┌─────────────────────────┐
                   │  Vapi Assistant (Maya)  │
                   │  GPT-4.1 + ElevenLabs   │
                   │     + Deepgram STT      │
                   └────────────┬────────────┘
                                │
                  Tool calls   ─┼─  Knowledge base queries
                                │   (Vapi-internal `default_query` on uploaded PDF)
                                ▼
                    ┌──────────────────────┐
                    │  n8n MCP Server      │
                    │  Trigger (SSE)       │
                    └──────────┬───────────┘
                               │
       ┌─────────┬─────────┬───┴────┬─────────────┐
       ▼         ▼         ▼        ▼             ▼
  log_lead   check_avail   book_meeting   transfer_to_vyas   end_of_call_report
  (+repeat   (sheet+cal)   (cal+SMS)     (Vapi-internal     (server webhook)
   detect)                                native, no n8n)
       │         │           │                              │
       ▼         ▼           ▼                              ▼
   Google     Google       Google +                    Google Sheet
    Sheet     Calendar    Calendar +                    (call log)
   (leads)   (read-only)  MobileMessage SMS
                          + Sheet update

  PLUS: reminder_sms (cron, every 15 min)
   ↳ reads Google Calendar → sends T-2h SMS reminders → updates sheet
```

### Components

- **Vapi assistant** — single assistant, single phone number for v1
- **n8n MCP Server Trigger** — public endpoint Vapi connects to with Bearer auth
- **4 n8n sub-workflows** — exposed as tools to the MCP server
- **Google Sheet** — two tabs: `leads` and `call_log`
- **Google Calendar** — Vyas's primary calendar
- **MobileMessage** — outbound SMS only

### Data flow on a typical call

1. Caller dials Vapi number → Maya answers
2. Maya queries n8n tool `log_lead` early (after capturing name + business) so we have a row even if they hang up
3. Maya answers questions using `default_query` against the uploaded KB PDF (no n8n call)
4. Caller agrees to book → Maya calls `check_availability` → returns next 5 open 20-min slots in business hours
5. Caller picks slot → Maya calls `book_meeting` → creates calendar event, sends SMS to caller + Vyas, updates lead row
6. Call ends → Vapi sends end-of-call webhook → n8n's `end_of_call_report` writes summary + outcome to call log

---

## 4. Call flow (wireframe)

```
┌─────────────────────────────────────────────────────────────┐
│ 1. GREET + AI DISCLOSURE                                    │
│    "Hi, this is Maya from CallCover — quick heads up,       │
│     I'm an AI receptionist. You called about our service    │
│     for tradies. Can I grab your name?"                     │
└─────────────────────────┬───────────────────────────────────┘
                          ▼
┌─────────────────────────────────────────────────────────────┐
│ 2. CAPTURE BASICS (30s)                                     │
│    - Name                                                   │
│    - Business name                                          │
│    - Trade type (plumber / sparkie / HVAC)                  │
│    - Suburb                                                 │
│    Tool: log_lead (writes initial row)                      │
└─────────────────────────┬───────────────────────────────────┘
                          ▼
┌─────────────────────────────────────────────────────────────┐
│ 3. QUALIFY (45s)                                            │
│    - "Roughly how many calls a day on a busy day?"          │
│    - "How many do you reckon you miss?"                     │
│    - "What do you currently do for after-hours?"            │
└─────────────────────────┬───────────────────────────────────┘
                          ▼
┌─────────────────────────────────────────────────────────────┐
│ 4. HANDLE QUESTIONS (variable)                              │
│    Common: pricing, "will it sound robotic?", reliability,  │
│            integrations, what if it gets it wrong           │
│    Source: KB PDF via default_query                         │
└─────────────────────────┬───────────────────────────────────┘
                          ▼
┌─────────────────────────────────────────────────────────────┐
│ 5. PITCH NEXT STEP                                          │
│    "Sounds like a fit. We do a 20-min call where you'll     │
│     see it set up live with your business name and your     │
│     service area. Got Tuesday at 2pm or Wednesday at 10?"   │
└─────────────────────────┬───────────────────────────────────┘
                          ▼
┌─────────────────────────────────────────────────────────────┐
│ 6. BOOK                                                     │
│    Tool: check_availability → return slots                  │
│    Tool: book_meeting → create event + SMS                  │
└─────────────────────────┬───────────────────────────────────┘
                          ▼
┌─────────────────────────────────────────────────────────────┐
│ 7. CLOSE                                                    │
│    "Booked. SMS coming through now, calendar invite to      │
│     your email. Talk soon."                                 │
└─────────────────────────┬───────────────────────────────────┘
                          ▼
                   END OF CALL
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│ 8. POST-CALL (Vapi webhook)                                 │
│    Workflow: end_of_call_report                             │
│    - Summary (2-3 sentences)                                │
│    - Outcome: BOOKED / LEAD-ONLY / HANGUP                   │
│    - Append to call_log sheet                               │
└─────────────────────────────────────────────────────────────┘
```

### Branching cases

- **Caller doesn't want to book** → Maya thanks them, confirms lead is captured ("I've got your details — Vyas will text you in the morning"), ends call. `log_lead` already wrote the row. No `book_meeting` call.
- **Caller is hostile / clearly wrong number** → Maya politely ends. Outcome = HANGUP.
- **Caller asks something not in KB** → Maya defers: "Good question — Vyas can answer that on the call. Want to grab a slot?"

---

## 5. System prompt structure

The full prompt lives in Vapi config. Outline:

### Identity (top)
- Name: Maya
- Role: AI receptionist for CallCover
- Personality: warm, fast, never robotic, slightly Australian-friendly tone (no "G'day mate" theatrics)
- AI disclosure required in greeting

### Style rules
- Responses under 15 words wherever possible (`max_tokens: 100`)
- Never volunteer information; answer what was asked
- Before any tool call: filler phrase ("one sec while I check my diary")
- If silence > 4 seconds: prompt the caller ("Still there?")
- Never quote pricing not in the KB
- Never make up case studies or claims
- Never argue with the caller

### Conversational flow (numbered, conditional)
1. Greet + disclose
2. Capture basics → call `log_lead`
3. Qualify (3 questions)
4. Q&A loop (use `default_query` for KB)
5. Pitch booking
6. If yes → `check_availability` → `book_meeting`
7. If no → confirm lead capture, close call
8. End call (Vapi handles via `endCall` tool when appropriate)

### Hard rules
- Always disclose AI in first 10 seconds
- Never claim to be human
- If caller asks "are you a person?": confirm AI immediately
- If caller wants to speak to Vyas now: take details, say he's not available right now, offer booking

### KB query examples
- Pricing → `default_query "tiers and pricing"`
- "Will it sound robotic?" → `default_query "voice quality"`
- ROI / value → `default_query "ROI math"`

---

## 6. n8n tools (4 workflows)

### 6.1 `log_lead`

**Purpose:** Capture lead row to sheet early in call, before booking outcome is known.

**Input from Vapi:**
- `caller_phone` (E.164)
- `name`
- `business_name`
- `trade`
- `suburb`

**Logic:**
1. Normalise `caller_phone` to E.164 format (e.g. `0412345678` → `+61412345678`)
2. **Repeat-caller check:** Look up `caller_phone` in `leads` sheet
3. If found: return `{success: true, lead_id: <existing>, repeat: true, prior_status: <status>}` (skip append)
4. If new caller:
   - Generate `lead_id` as `LEAD-` + (sheet row count + 1) zero-padded to 3 digits (e.g. `LEAD-042`)
   - Append row to `leads` sheet with timestamp, status = "new"
   - Return `{success: true, lead_id, repeat: false}`

**Sheet columns:** `lead_id, timestamp, caller_phone, name, business_name, trade, suburb, status, notes`

---

### 6.2 `check_availability`

**Purpose:** Return next 5 open 20-minute slots from Vyas's Google Calendar within business hours.

**Input from Vapi:**
- `from_date` (default: tomorrow)
- `days_ahead` (default: 14, max: 30) — used when caller rejects all initial slots and Maya needs to extend the search window

**Logic:**
1. Read Google Calendar Get Many Events from `from_date` to +14 days
2. Generate candidate slots: 20-min slots within Mon–Fri 9am–5pm AEST
3. Filter out slots overlapping any existing event
4. Return first 5 available slots formatted as human-readable strings

**Output:** `{slots: ["Tuesday April 28 at 2:00pm", "Wednesday April 29 at 10:00am", ...]}`

---

### 6.3 `book_meeting`

**Purpose:** Create the calendar event, send SMS, update lead row.

**Input from Vapi:**
- `lead_id`
- `slot_iso` (e.g. "2026-04-28T14:00:00+10:00")
- `caller_phone`
- `name`
- `business_name`

**Note:** n8n formats `slot_iso` to `slot_human` (e.g. "Tuesday April 28 at 2:00pm AEST") via a Function node before SMS templates use it. Vapi only passes ISO format; humanization is backend-side for consistency.

**Logic (n8n nodes in sequence):**
1. **Concurrent slot race guard** — re-check Google Calendar for events overlapping the requested `slot_iso`. If any found, return `{success: false, reason: "slot_taken"}` so Maya can offer different slots.
2. **Google Calendar — Create Event**
   - Title: `CallCover demo — {{name}} ({{business_name}})`
   - Description: lead_id, business, trade, suburb
   - Add Google Meet link
   - Invite Vyas's email
3. **Google Sheets — Update Row** (`leads` sheet)
   - Set status = "booked"
   - Set booking_slot = slot_iso
   - Set calendar_event_id
3. **MobileMessage — Send SMS to caller**
   - Body: `"Hi {{name}}, your CallCover demo is booked for {{slot_human}}. Vyas will call this number then. Reply CANCEL or email vyas@callcover.com.au to reschedule."`
4. **MobileMessage — Send SMS to Vyas**
   - Body: `"NEW BOOKING: {{name}} ({{trade}}, {{business_name}}, {{suburb}}). {{slot_human}}. Mobile: {{caller_phone}}."`
5. Return `{success: true, calendar_event_id}`

---

### 6.4 `transfer_to_vyas` (Vapi-internal, no n8n needed)

**Purpose:** Warm-transfer the call to Vyas's mobile when the caller asks to speak to a human.

**Implementation:** Vapi's native `transferCall` tool type. No n8n workflow. Configured directly in the assistant's `tools` array.

**Behaviour:**
- Maya calls the tool → Vapi rings Vyas's mobile
- If answered within 20s: caller is bridged
- If not answered: returns `transfer_failed: true` so Maya can fall back to "I'll have him call you back"

**Cost:** Standard Vapi telephony rate for the second leg + standard outbound call to Vyas.

---

### 6.5 `reminder_sms` (cron, NOT exposed via MCP)

**Purpose:** Send T-2h SMS reminder to callers who booked a demo. Cuts no-show rates 25-40%.

**Trigger:** n8n Schedule Trigger, every 15 minutes, 24/7.

**Logic:**
1. Read upcoming Google Calendar events from now to now + 2h15m
2. For each event with title prefix "CallCover demo":
   - Parse `caller_phone` from event description
   - Check `leads` sheet — if `reminder_sent` flag already true, skip
   - Send SMS via MobileMessage:
     > "Reminder: your CallCover demo with Vyas is at {{slot_human}} (about 2 hours from now). Reply C to confirm or R to reschedule (we'll sort it)."
   - Mark `reminder_sent: true` in the leads sheet
3. Log a row to `call_log` sheet for visibility (`outcome: REMINDER_SENT`)

**Failure mode:** If MobileMessage SMS fails, log error but don't retry within same window — the next 15-min run will pick it up.

**Sheet additions:** Add `reminder_sent` column to `leads` tab.

---

### 6.6 `end_of_call_report`

**Purpose:** Receive Vapi's end-of-call webhook, write to call log.

**Input from Vapi (via server webhook, not MCP tool):**
- Full call payload — transcript, summary, structured data, duration

**Logic:**
1. Parse payload
2. Append row to `call_log` sheet

**Sheet columns:** `call_id, timestamp, caller_phone, duration_sec, summary, outcome, lead_id, transcript_url`

**Outcome values:** `BOOKED | LEAD-ONLY | HANGUP | NOT-FIT | TRANSFERRED`

(Configured in Vapi's Analysis section to auto-extract `outcome` AND `lead_id` from transcript via structured data. Vapi structured-data schema: `{outcome: enum, lead_id: string}`.)

**NOT-FIT classification:** Maya does not declare callers "not-fit" mid-call. The outcome is auto-classified post-call by Vapi's analysis prompt when the transcript shows the caller is outside NSW/VIC, not a tradie, or otherwise off-ICP. Maya's job is to capture and qualify warmly; classification is a back-office concern.

---

## 7. Data model

### Google Sheet: `CallCover Ops`

**Tab 1: `leads`**

| Column | Type | Notes |
|---|---|---|
| lead_id | string | Auto-incremented `LEAD-001` format |
| timestamp | datetime | When `log_lead` ran |
| caller_phone | string | E.164 |
| name | string | |
| business_name | string | |
| trade | string | plumber / sparkie / HVAC / other |
| suburb | string | |
| status | enum | new / booked / not-fit / hangup / transferred |
| booking_slot | datetime | populated by `book_meeting` |
| calendar_event_id | string | populated by `book_meeting` |
| reminder_sent | bool | set true by `reminder_sms` cron |
| notes | string | freeform from end-of-call summary |

**Tab 2: `call_log`**

| Column | Type | Notes |
|---|---|---|
| call_id | string | from Vapi |
| timestamp | datetime | call start |
| caller_phone | string | |
| duration_sec | int | |
| summary | string | from Vapi end-of-call analysis |
| outcome | enum | BOOKED / LEAD-ONLY / HANGUP / NOT-FIT |
| lead_id | string | FK to `leads` |
| transcript_url | string | Vapi-hosted |

### Google Calendar

- Single calendar (Vyas's primary)
- Business hours (visible to `check_availability`): Mon–Fri 9am–5pm AEST
- Slot length: 20 min
- Buffer: 0 (v1; add 10-min buffer in v1.1 if back-to-back becomes painful)

---

## 8. Knowledge base PDF

**File:** `callcover_kb.pdf` uploaded to Vapi Files

**Sections (3-5 pages):**

1. **What we do** (½ page)
   - One-line: "AI receptionist that picks up when you can't"
   - Replaces: voicemail, missed calls, after-hours service

2. **Pricing** (1 page)
   - **CallCover Pro — $300/week** (billed weekly via Stripe)
   - **Setup fee:** $300 one-time (number provisioning, config, voice tuning, test calls, postcode + service area setup)
   - Includes: 24/7 full coverage, AU phone number, lead log dashboard, SMS notifications, call recordings, unlimited service updates
   - Fair use: up to 250 calls/month included. Above that: $2/call.
   - No lock-in: cancel any week, prorated.

3. **ROI math (plumbing example)** (1 page)
   - **The headline:** *"$300 a week. One captured callout pays for it."*
   - Average plumbing emergency callout: $400–800 (callout fee + first hour)
   - Typical missed calls/month for a busy plumbing co: 30–60
   - At ~35% capture rate → 10–20 recovered jobs/month → **$4,000–$16,000 in recovered revenue**
   - Against $1,200–$1,300/month in CallCover fees → **3–10× ROI**
   - Even worst case (10 missed calls/mo, 35% capture): 3.5 jobs × $400 = $1,400 recovered. Still net positive.
   - Tradies under ~10 missed calls/mo are not the target ICP.

4. **Objection bank** (1 page)
   - "Will it sound robotic?" → "You're talking to it now. Tell me how it sounds."
   - "What if it gets something wrong?" → "Every call is logged + you get an SMS for every job. Worst case you call them back."
   - "I don't want a new app" → "There's no app. We text you. That's it."
   - "$300 a week is a lot" → "It's a job a week. If we're not capturing at least one job a week for you, you're not the right fit and we'll part ways."
   - "Why weekly?" → "Same way you pay subbies. Matches cashflow. One job covers the week."
   - "What about my existing customers calling?" → "We answer every call 24/7 — it's full coverage. If you'd prefer we only kick in after-hours, that's a different setup we can do."
   - "How fast does it set up?" → "20 minutes. We provision the number, you forward your phone to it. Done."
   - "Can I cancel anytime?" → "Yes, monthly. No lock-in."
   - "What if I get a weird call?" → "Logged in your dashboard. You can listen to every call."
   - "Does it know my service area?" → "Yes — you give us postcodes, anything outside it politely declines."
   - "What about prices?" → "It tells customers your callout fee but never quotes the job — your tech does that on-site."
   - "Do you handle gas / specialty work?" → "Yes — you tell us what trades you cover, the bot only books those."

5. **What's included / what's not** (½ page)
   - Included: number, bot, SMS notifications, lead log, call recordings
   - Not included: dispatch software, accounting integration, CRM (yet), outbound calling

---

## 9. Phone routing & ad funnel

- **Vapi number:** new AU number provisioned in Vapi dashboard, assigned to Maya assistant
- **Caller ID for SMS:** MobileMessage AU number with sender ID "CallCover"
- **Ad creative published number:** the Vapi number directly (no forwarding needed for v1 since this is Vyas's own bot, not a tradie's existing line)

For meta ad creative, mention the number in click-to-call ads:
- "Call us on [number] — talk to our AI receptionist live"
- The ad itself is the ICP filter (targets emergency plumbers via interests + LinkedIn job titles)

---

## 10. SMS automation

| SMS | Recipient | Trigger | Sender | Cost |
|---|---|---|---|---|
| Booking confirmation | Caller | After `book_meeting` succeeds | MobileMessage AU | ~$0.02 AUD |
| Booking notification | Vyas | Same trigger | MobileMessage AU | ~$0.02 AUD |

Templates defined in §6.3.

**Reminder SMS (v1.1, not v1):** Scheduled n8n cron workflow runs hourly, queries calendar for events in next hour with status=booked, sends caller a reminder. Skip in v1 to reduce surface area.

---

## 11. Cost estimate

### Variable costs per call (assumes 4-min average for sales bot)

| Component | Cost USD |
|---|---|
| Vapi platform | $0.05 × 4 = $0.20 |
| GPT-4.1 LLM | ~$0.06 × 4 = $0.24 |
| ElevenLabs TTS | $0.08 × 4 = $0.32 |
| Deepgram STT | $0.01 × 4 = $0.04 |
| Vapi telephony | $0.01 × 4 = $0.04 |
| MobileMessage SMS (×2 @ $0.02 AUD) | ~$0.025 USD |
| **Total per call** | **~$0.92 USD ≈ $1.42 AUD** |

### Monthly fixed

| Item | Cost AUD |
|---|---|
| Vapi AU phone number | $3 |
| MobileMessage account (alphanumeric sender, no number rental) | $0 |
| n8n Cloud (trial → Starter) | $0 (trial) → $40 |
| Google Workspace | (existing) |
| ElevenLabs subscription | $0 (pay-per-use through Vapi) |

### Run cost at typical volumes

| Calls/mo | Variable AUD | Fixed AUD | Total AUD |
|---|---|---|---|
| 20 | $28 | $45 | **$73** |
| 50 | $70 | $45 | **$115** |
| 100 | $140 | $45 | **$185** |

For Vyas's own sales funnel, $73–$185/mo is the operational cost. Compared to one closed deal at $999/mo setup + $299–$999/mo MRR, breakeven is well under one client.

---

## 12. Build phases (becomes implementation plan)

### Phase 1 — Static assets (1–2 hours, no integrations)
1. Write KB PDF content (sections 1–5 above)
2. Write Maya's system prompt v1
3. Sketch Vapi assistant config JSON

### Phase 2 — Backend (2–4 hours)
1. Stand up n8n (Cloud trial)
2. Build the 4 workflows
3. Configure MCP Server Trigger
4. Set up Google Calendar OAuth
5. Set up Google Sheets credentials
6. Set up MobileMessage credentials + AU number

### Phase 3 — Voice front-end (1–2 hours)
1. Provision Vapi AU number
2. Create Maya assistant (model, voice, transcriber)
3. Upload KB PDF
4. Wire MCP tool to n8n
5. Configure end-of-call webhook
6. Configure structured-data extraction (outcome field)

### Phase 4 — Test & iterate (2–6 hours)
1. Make 10+ test calls covering all branches (book, no-book, hangup, hostile)
2. Tune system prompt based on what you hear
3. Adjust voice settings (speed, stability)
4. Verify SMS deliverability
5. Verify sheet writes are correct

### Phase 5 — Ship
1. Migrate n8n to self-hosted (Hetzner $5/mo) when comfortable
2. Launch Meta ad campaign to AU plumbers
3. Monitor call log daily
4. Iterate prompt weekly based on transcripts

**Total estimated build time:** 6–14 hours of Vyas's time (excluding ad campaign work).

---

## 13. Success metrics (first 30 days)

| Metric | Target | Why |
|---|---|---|
| Calls answered without disconnect | ≥ 95% | Reliability bar |
| Avg call duration | 2.5–4 min | Cost + quality balance |
| Bookings / total calls | ≥ 30% | Funnel conversion proxy |
| Show-up rate on booked demos | ≥ 60% | SMS confirmation effectiveness |
| Closed deals / demos | ≥ 20% | Sales effectiveness (Vyas's job, not bot's) |
| Cost per booking (Meta + voice) | ≤ $80 AUD | Unit economics |

---

## 14. Open questions / risks

1. **Vapi AU number availability.** Need to verify Vapi has AU numbers in stock; if not, fall back to MobileMessage AU number ported into Vapi.
2. **Voice latency on AU calls.** Vapi infrastructure is US-hosted; AU callers may notice latency. Mitigation: pick the lowest-latency model + voice combo, test on real calls before launch.
3. **Compliance — Australian Privacy Principles.** Lead data + call recordings in Google Sheets. Acceptable for v1 (low-volume founder data) but needs proper Privacy Policy + consent disclosure on the call before launching ads at scale.
4. **Meta ad approval.** "AI calls you" might trigger Meta ad review. Have B-version creative ready that doesn't lead with AI.
5. **Edge cases not in scope.** Caller calls back to update info — v1 has no caller lookup. Acceptable risk; v2 adds it if it becomes a pain point.
6. **What happens if all 5 offered slots are rejected.** Bot offers another date range. Edge case in `check_availability` — return slots from a wider window.

---

## 15. Future product (not v1)

The actual product CallCover sells — the **trades-bot** that replaces the salon-style 7-tool n8n template — is documented separately. v1 is *only* Vyas's sales receptionist. Once 3–5 paying clients close, the trades-bot becomes a separate spec.

Trades-bot v1 is expected to be ~5 n8n tools (triage + log + emergency dispatch + window booking + service-area check), Tier 1 SMS-only as the default product, with Tier 2 (Google Calendar) as an upsell. This is a future spec.

---

## Approval

- [ ] Vyas reviews and signs off on this design
- [ ] Spec passes spec-document-reviewer pass
- [ ] Implementation plan created (next skill: `superpowers:writing-plans`)
