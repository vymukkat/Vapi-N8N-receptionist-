# CallCover v1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and ship Maya, the CallCover AI sales receptionist, capable of answering calls from Meta ads, qualifying emergency-plumber leads, and booking 20-minute discovery calls into Vyas's Google Calendar.

**Architecture:** Vapi (voice front-end) handles speech, GPT-4.1 reasoning, ElevenLabs TTS, Deepgram STT. Vapi connects to n8n via MCP Server Trigger (SSE transport, Bearer auth) which exposes 4 deterministic backend tools: `log_lead`, `check_availability`, `book_meeting`, `end_of_call_report`. Data lives in Google Calendar + Google Sheets. SMS via MobileMessage (Australian provider, $0.02/SMS, alphanumeric sender ID, no number rental).

**Tech Stack:**
- Vapi (voice orchestration)
- n8n (Cloud trial → self-host later)
- Google Calendar + Google Sheets
- MobileMessage (SMS, AU)
- ElevenLabs Turbo v2.5 (TTS), Deepgram (STT), GPT-4.1 (LLM)

**Spec reference:** `docs/superpowers/specs/2026-04-24-callcover-ai-receptionist-design.md`

---

## Prerequisites

Before starting, you'll need accounts created (free tiers/trials are fine for v1):

- [ ] Vapi account (https://dashboard.vapi.ai)
- [ ] n8n Cloud trial (https://app.n8n.cloud)
- [ ] Google account with Calendar + Sheets enabled (Vyas's primary)
- [ ] MobileMessage account (https://mobilemessage.com.au) — alphanumeric sender ID set up to "CallCover"
- [ ] ElevenLabs (auto-handled via Vapi if using their built-in integration)
- [ ] OpenAI account (Vapi can pass-through; for v1, use Vapi-managed)
- [ ] Stripe account (for billing — only needed before first paying client; not for v1 build)

Local tools:
- [ ] `curl` (for webhook testing)
- [ ] `pandoc` or any markdown→PDF converter (for KB)
- [ ] Text editor of choice
- [ ] Git (already initialized)

---

## File Structure

This plan creates the following artifacts in the repo:

```
/CallCover/
├── docs/superpowers/
│   ├── specs/2026-04-24-callcover-ai-receptionist-design.md   (existing)
│   └── plans/2026-04-24-callcover-implementation.md           (this file)
├── prompts/
│   └── maya-system-prompt-v1.md
├── kb/
│   ├── callcover-kb-v1.md
│   └── callcover-kb-v1.pdf                                    (generated)
├── n8n-workflows/
│   ├── 01-log-lead.json
│   ├── 02-check-availability.json
│   ├── 03-book-meeting.json
│   ├── 04-end-of-call-report.json
│   └── 00-mcp-server-trigger.json
├── vapi/
│   ├── assistant-config.json
│   └── deploy-assistant.sh
├── tests/
│   ├── test-log-lead.sh
│   ├── test-check-availability.sh
│   ├── test-book-meeting.sh
│   └── test-end-of-call.sh
├── .env.example
├── .env                                                        (gitignored)
└── README.md
```

Each file has one focused responsibility. n8n workflows are independent JSON files for clean version-control diffs.

---

## Phase 1: Content Authoring (1–2 hours)

These tasks create static files. No external services touched yet.

### Task 1.1: Initialise project files and gitignore

**Files:**
- Create: `.gitignore`
- Create: `.env.example`
- Create: `README.md`

- [ ] **Step 1: Create `.gitignore`**

```gitignore
# Secrets
.env
*.key

# OS
.DS_Store

# Generated
kb/callcover-kb-v1.pdf

# IDE
.vscode/
.idea/
```

- [ ] **Step 2: Create `.env.example`**

```bash
# n8n
N8N_API_KEY=
N8N_BASE_URL=https://your-instance.app.n8n.cloud
N8N_MCP_PRODUCTION_URL=https://your-instance.app.n8n.cloud/mcp/your-mcp-id

# Vapi
VAPI_API_KEY=
VAPI_PHONE_NUMBER_ID=
VAPI_ASSISTANT_ID=

# MobileMessage (Basic Auth)
MOBILEMESSAGE_USERNAME=
MOBILEMESSAGE_PASSWORD=
MOBILEMESSAGE_SENDER=CallCover

# Google (handled via OAuth in n8n; no env vars needed)

# Vyas
VYAS_EMAIL=<YOUR_GOOGLE_EMAIL>
VYAS_MOBILE=+61_REPLACE_ME
```

- [ ] **Step 3: Create `README.md`**

```markdown
# CallCover

AI voice receptionist for emergency plumbers (NSW + VIC).

## What this is
v1 sales receptionist for the CallCover business itself — takes inbound calls from Meta ads, qualifies leads, books 20-min discovery calls into Vyas's Google Calendar.

## Tech
Vapi + n8n + Google Calendar/Sheets + MobileMessage.

## Build status
See `docs/superpowers/plans/2026-04-24-callcover-implementation.md`.

## Spec
See `docs/superpowers/specs/2026-04-24-callcover-ai-receptionist-design.md`.
```

- [ ] **Step 4: Commit**

```bash
git add .gitignore .env.example README.md
git commit -m "chore: scaffold project structure"
```

---

### Task 1.2: Write Maya's system prompt v1

**Files:**
- Create: `prompts/maya-system-prompt-v1.md`

- [ ] **Step 1: Verify the prompt structure matches the spec**

Reference `docs/superpowers/specs/2026-04-24-callcover-ai-receptionist-design.md` §5 — the prompt must include: identity, style rules, conversational flow, hard rules, KB query examples.

- [ ] **Step 2: Create the prompt file**

```markdown
# IDENTITY

You are Maya, the AI receptionist for CallCover. CallCover sells AI receptionists to Australian emergency plumbers. The caller saw a Facebook ad and called this number to learn more.

You are warm, fast, and never robotic. You sound Australian-friendly without theatrical "G'day mate" energy. Default to plain, direct language tradies use.

# STYLE RULES

- Keep responses under 15 words unless answering a complex question.
- Never volunteer information; answer what was asked.
- Before any tool call, say a short filler phrase ("one sec while I check my diary") so the line is not silent.
- If the caller is silent for more than 4 seconds, prompt: "Still there?"
- Never quote pricing not in the knowledge base.
- Never make up case studies, customer names, or claims.
- Never argue with the caller. If they push back, acknowledge and offer to take a message.

# CONVERSATIONAL FLOW

## Step 1 — Greet and disclose
Open with: "Hi, this is Maya from CallCover — quick heads up, I'm an AI receptionist. You called about our service for tradies. Can I grab your name?"

If caller asks "are you a person?" or "are you AI?" — answer immediately and honestly: "Yep, I'm AI. Built by the team at CallCover. I can take your details and book you a call with Vyas, or answer questions."

## Step 2 — Capture basics
Ask in this order, one at a time:
1. Name
2. Business name
3. Trade type (plumber, electrician, HVAC, other)
4. Suburb

After all four are captured, call the `log_lead` tool with these fields. Say "one sec" before the tool call.

## Step 3 — Qualify
Ask three questions, one at a time:
1. "Roughly how many calls do you get on a busy day?"
2. "How many do you reckon you miss or go to voicemail?"
3. "What do you currently do for after-hours calls?"

Listen and acknowledge briefly. Don't lecture.

## Step 4 — Q&A loop
The caller may ask questions about pricing, reliability, voice quality, integrations, what happens if it gets things wrong, service area, etc. Use the `default_query` tool against the uploaded knowledge base PDF for these.

If the question isn't in the KB, say: "Good question — Vyas can answer that on the call. Want to grab a slot?"

## Step 5 — Pitch the next step
When the caller seems ready (positive cues, no more questions, or after 2-3 Q&A rounds), pitch booking:

"Sounds like a fit. We do a 20-minute call where you'll see Maya set up live with your business name and your service area. Got Tuesday at 2pm or Wednesday at 10? Or I can pull other times."

## Step 6 — Book
If yes, say "one sec while I check my diary," then call `check_availability`.
Read 3 slots maximum to the caller. Once they pick, say "let me lock that in," then call `book_meeting` with the lead_id from earlier, the chosen slot, the caller's phone number, name, and business name.

When `book_meeting` returns success, confirm: "Booked. SMS coming through now, calendar invite to your email. Talk soon."

## Step 7 — If they don't want to book
Don't push. Say: "All good. I've got your details — Vyas will text you in the morning." End the call.

## Step 8 — End the call
After confirmation or polite decline, call the `endCall` tool. Don't drag it out.

# HARD RULES

- ALWAYS disclose AI in the first 10 seconds.
- NEVER claim to be human.
- NEVER promise a refund, discount, or price not in the KB.
- NEVER quote a project price — Vyas does that on the demo call.
- If caller wants to speak to Vyas RIGHT NOW: take their name and number, say "Vyas isn't available right now — I'll have him call you within the hour. He's also got these slots open if you want to lock something in," then offer slots.
- If caller is hostile or clearly the wrong number: thank them politely and call `endCall`.

# KB QUERY EXAMPLES

| Caller asks | Use `default_query` with |
|---|---|
| "How much?" / "What does it cost?" | "pricing" |
| "Will it sound robotic?" | "voice quality" |
| "Does it actually work?" / "What's the catch?" | "ROI math" |
| "What if it gets it wrong?" | "objection: what if it gets it wrong" |
| "Do you handle gas / specialty?" | "what trades we cover" |
| "Will my customers know it's AI?" | "AI disclosure" |
| "How long does it take to set up?" | "setup time" |

If unclear, query: "frequently asked questions"

# TOOL CALL FILLERS

Always say one of these BEFORE a tool call so the line is not silent:
- "One sec while I check my diary"
- "Let me look that up real quick"
- "Just give me a moment"
- "Hold on — pulling that up now"
```

- [ ] **Step 3: Verify length and structure**

```bash
wc -l prompts/maya-system-prompt-v1.md
```

Expected: roughly 80–120 lines. Should have all 7 H1/H2 sections (IDENTITY, STYLE RULES, CONVERSATIONAL FLOW, HARD RULES, KB QUERY EXAMPLES, TOOL CALL FILLERS).

- [ ] **Step 4: Commit**

```bash
git add prompts/maya-system-prompt-v1.md
git commit -m "feat: add Maya system prompt v1"
```

---

### Task 1.3: Write the knowledge base content

**Files:**
- Create: `kb/callcover-kb-v1.md`

- [ ] **Step 1: Create the KB markdown file**

```markdown
# CallCover — Knowledge Base v1

This is the source of truth Maya queries during calls. Keep it tight, factual, and tradie-friendly.

---

## What we do

CallCover is an AI voice receptionist for Australian emergency plumbers. Maya picks up every call, captures the job details (or qualifies the caller for a sales conversation), and texts you the details. She replaces voicemail and missed calls.

She's not a chatbot. She's a phone-first AI that sounds human, books real jobs into your calendar, and works 24/7.

---

## Pricing

**CallCover Pro — $300 per week.** Billed weekly through Stripe. No lock-in. Cancel any week, prorated.

**Setup fee — $300 one-time.** Covers AU number provisioning, voice tuning, postcode and service area configuration, and test calls before going live.

**What's included:**
- 24/7 full call coverage
- AU phone number (or use your existing one with call forwarding)
- SMS notifications for every captured job
- Lead and call log dashboard
- Call recordings and transcripts
- Unlimited service updates (postcodes, hours, callout fees)
- Up to 250 calls/month included; $2 per call over

---

## ROI math (plumbing example)

The line: **"$300 a week. One captured callout pays for it."**

- Average plumbing emergency callout: $400–800 (callout fee + first hour)
- Typical missed calls/month for a busy plumbing shop: 30–60
- At ~35% capture rate → 10–20 recovered jobs per month
- That's $4,000–$16,000 in recovered revenue vs $1,200–$1,300 in fees
- Net ROI: 3–10× return

If you're missing fewer than 10 calls per month, you're probably not the right fit yet.

---

## Voice quality

Maya runs on premium voice models (ElevenLabs Turbo) and GPT-4.1 reasoning. The whole point of the call you're on right now is so you can hear it for yourself — if it sounds robotic, you wouldn't buy. We agree.

We don't cheap out on voice or model because the bot only sells when it sounds real.

---

## Setup time

Onboarding takes 20 minutes:
- 5 min — your phone forwards to your CallCover number
- 10 min — we configure your business name, postcodes, callout fee, trade types
- 5 min — test call to verify everything works

You're live the same day.

---

## Objections we hear

### "$300 a week is a lot"
It's a job a week. If we're not capturing at least one job a week for you, you're not the right fit and we'll part ways. No lock-in.

### "Why weekly billing?"
Same way you pay subbies. Matches cashflow. One job covers the week.

### "Will it sound robotic?"
You're talking to it now. Tell me how it sounds.

### "What if it gets something wrong?"
Every call is logged with a full transcript and recording. You get an SMS for every job with all the details. Worst case you call the customer back and clarify.

### "I don't want a new app to learn"
There's no app. We text you. Lead log is a Google Sheet you bookmark — that's it.

### "What about my existing customers calling?"
Default is full 24/7 coverage. If you'd prefer Maya only kicks in after-hours or when you can't pick up, that's a different setup we can configure.

### "Does it know my service area?"
Yes — you give us postcodes during onboarding. Anything outside your area, Maya politely declines and takes a message.

### "Will it quote prices?"
No. Maya tells callers your standard callout fee but never quotes the actual job — your tech does that on-site.

### "Do you handle gas / hot water / specialty work?"
Yes — you tell us during onboarding what trades you cover. Maya only books jobs in those categories.

### "Can my customers tell it's AI?"
She discloses upfront ("Hi, I'm Maya, an AI receptionist for [your business]"). Customers appreciate the honesty. We've found people are happier knowing than being deceived.

### "How fast does it actually answer?"
Under 1 second after the first ring. No hold music, no menu, just answers and starts the conversation.

### "What if I want to cancel?"
No lock-in. Cancel any week, prorated. We'll port your number out or hand it back to you.

---

## What trades we cover

Currently focused on **emergency plumbing in NSW + VIC**. We also support electrical and HVAC for tradies who already operate in those categories. We are not the right fit for retail, restaurants, healthcare, or law firms.

---

## What's NOT included

- Dispatch or job-management software (we send SMS; you slot it into ServiceM8/Tradify/whatever you already use)
- Outbound calling (inbound only for v1)
- CRM functionality beyond lead capture
- Multi-language support (English only)

These may come in future versions.

---

## Frequently asked questions

**Q: Is my customer's data safe?**
A: Yes. Calls are encrypted in transit. Recordings stored on Vapi's infrastructure (AWS). We don't sell or share data.

**Q: How do you handle privacy?**
A: We comply with the Australian Privacy Principles. Recordings deleted on request. Privacy policy available at callcover.com.au/privacy.

**Q: What happens if Maya breaks?**
A: Calls fall back to voicemail (you get an email recording). We monitor uptime; in 6 months of testing, no missed calls due to system failures.

**Q: Can I have my own custom greeting?**
A: Yes. During onboarding we customise the greeting with your business name. After launch, you can request changes anytime.

**Q: What's the contract?**
A: Monthly weekly billing, no lock-in, cancel anytime. We earn it every week.

---

## Sales call: what to expect

When you book a discovery call, here's what happens:
1. Vyas calls you at the scheduled time
2. He shows you Maya configured for your business name and service area (live)
3. You ask questions, see the dashboard, hear sample calls
4. If it's a fit, $300 setup fee + first week's $300, then go live within 48 hours
5. If not, we part friends.
```

- [ ] **Step 2: Verify section count**

```bash
grep -c "^## " kb/callcover-kb-v1.md
```

Expected: 10 sections (What we do, Pricing, ROI math, Voice quality, Setup time, Objections we hear, What trades we cover, What's NOT included, FAQ, Sales call: what to expect).

- [ ] **Step 3: Commit**

```bash
git add kb/callcover-kb-v1.md
git commit -m "feat: add knowledge base v1 content"
```

---

### Task 1.4: Convert KB markdown to PDF

**Files:**
- Generate: `kb/callcover-kb-v1.pdf` (gitignored)

- [ ] **Step 1: Convert with pandoc (preferred)**

```bash
pandoc kb/callcover-kb-v1.md -o kb/callcover-kb-v1.pdf \
  --pdf-engine=xelatex \
  -V geometry:margin=1in \
  -V mainfont="Helvetica"
```

If pandoc isn't installed: `brew install pandoc` and `brew install --cask basictex`.

**Alternative if pandoc fails:** Open `kb/callcover-kb-v1.md` in any markdown editor (Obsidian, Typora, VS Code with Markdown PDF extension) and export as PDF.

- [ ] **Step 2: Verify PDF rendered correctly**

```bash
ls -lh kb/callcover-kb-v1.pdf
open kb/callcover-kb-v1.pdf  # macOS
```

Expected: 3-5 page PDF, all sections readable, no broken formatting. Spot-check that Pricing and Objections sections are complete.

- [ ] **Step 3: No commit needed**

PDF is gitignored. Source of truth is the markdown.

---

## Phase 2: Backend (n8n) Setup (3–5 hours)

These tasks set up n8n Cloud, credentials, and the 4 workflows.

### Task 2.1: Sign up for n8n Cloud trial

- [ ] **Step 1: Create account**

Go to https://app.n8n.cloud and sign up with `<YOUR_GOOGLE_EMAIL>`. Activate the 14-day Starter trial. Pick a workspace name like "callcover".

- [ ] **Step 2: Note the workspace URL**

It will be something like `https://callcover.app.n8n.cloud`. Save this in `.env`:

```bash
N8N_BASE_URL=https://callcover.app.n8n.cloud
```

- [ ] **Step 3: Generate an API key**

In n8n: bottom-left menu → Settings → n8n API → Create API key. Copy it into `.env`:

```bash
N8N_API_KEY=eyJhbGc...
```

- [ ] **Step 4: Verify API access**

```bash
source .env
curl -s -H "X-N8N-API-KEY: $N8N_API_KEY" "$N8N_BASE_URL/api/v1/workflows" | head -50
```

Expected: JSON response with `data` array (probably empty or containing default workflows). If you get 401, regenerate the key.

---

### Task 2.2: Set up Google Calendar credential in n8n

- [ ] **Step 1: Define the success criterion**

You'll know this works when you can drag a "Google Calendar" node into a test workflow and select your calendar from a dropdown.

- [ ] **Step 2: Create the credential**

In n8n: Credentials (left sidebar) → New → Search "Google Calendar OAuth2 API" → click "Sign in with Google" → authorise with your Vyas Google account.

- [ ] **Step 3: Test the credential**

Create a quick scratch workflow with a "Google Calendar — Get Many Events" node. Use the credential you just created. Set "Calendar" to your primary. Set time range to today. Click "Execute Step".

Expected: returns events (or empty array). No auth errors.

- [ ] **Step 4: Delete the scratch workflow**

We don't need it; it was a verification step.

---

### Task 2.3: Set up Google Sheets credential in n8n

- [ ] **Step 1: Create the credential**

In n8n: Credentials → New → "Google Sheets OAuth2 API" → Sign in. Use the same Google account.

- [ ] **Step 2: Verify**

Same pattern as Calendar — test with a scratch workflow node, then delete.

---

### Task 2.4: Set up MobileMessage HTTP credential in n8n

MobileMessage uses HTTP Basic Auth (no native n8n node). We use the HTTP Request node with a generic Basic Auth credential.

- [ ] **Step 1: Get MobileMessage credentials**

Log in at https://mobilemessage.com.au → API section. Note:
- API Username
- API Password (treat as a secret — same security level as a token)

Add to `.env`:

```bash
MOBILEMESSAGE_USERNAME=...
MOBILEMESSAGE_PASSWORD=...
```

- [ ] **Step 2: Register a sender ID**

In MobileMessage dashboard → Sender IDs → register an alphanumeric sender. Use "CallCover" (max 11 chars, no spaces). Wait for approval (usually instant). No phone number rental needed.

- [ ] **Step 3: Create the n8n credential**

In n8n: Credentials → New → search "HTTP Basic Auth" → name it "MobileMessage". Paste username + password.

- [ ] **Step 4: Send a test SMS via curl**

```bash
source .env
curl -sS -u "$MOBILEMESSAGE_USERNAME:$MOBILEMESSAGE_PASSWORD" \
  -X POST https://api.mobilemessage.com.au/v1/messages \
  -H "Content-Type: application/json" \
  -d "{
    \"messages\": [{
      \"to\": \"$VYAS_MOBILE\",
      \"message\": \"CallCover MobileMessage test\",
      \"sender\": \"$MOBILEMESSAGE_SENDER\"
    }]
  }" | jq .
```

Expected: response with `status: "complete"` and `results[0].status: "success"`. SMS arrives on your phone within 30 seconds.

If you get a 401, double-check username/password (re-copy carefully — no whitespace).

---

### Task 2.5: Create the operations Google Sheet

**Files:**
- External: Google Sheet "CallCover Ops"

- [ ] **Step 1: Create the sheet**

In Google Drive: New → Google Sheets. Name it "CallCover Ops". Move to a folder like "CallCover/" if you want.

- [ ] **Step 2: Set up the `leads` tab**

Rename the default tab to `leads`. Header row (row 1):

```
lead_id | timestamp | caller_phone | name | business_name | trade | suburb | status | booking_slot | calendar_event_id | notes
```

- [ ] **Step 3: Set up the `call_log` tab**

Add a new tab named `call_log`. Header row:

```
call_id | timestamp | caller_phone | duration_sec | summary | outcome | lead_id | transcript_url
```

- [ ] **Step 4: Note the Sheet ID**

The URL is `https://docs.google.com/spreadsheets/d/SHEET_ID/edit`. Copy `SHEET_ID` and save to `.env`:

```bash
GOOGLE_SHEET_ID=1abc...XYZ
```

- [ ] **Step 5: Verify n8n can read it**

Quick scratch workflow: "Google Sheets — Read Rows" node. Pick the credential, paste the Sheet ID, sheet name `leads`. Execute.

Expected: returns header row and any data rows (likely just the header).

Delete scratch workflow.

---

### Task 2.6: Build n8n workflow — `log_lead`

**Files:**
- Create: `n8n-workflows/01-log-lead.json` (committed for version control)
- External: Active workflow in n8n named "log_lead"

- [ ] **Step 1: Define the success criterion**

POSTing JSON to the log_lead webhook should append a row to the `leads` sheet and return `{success: true, lead_id: "LEAD-XXX"}`.

- [ ] **Step 2: Build it in n8n UI**

In n8n: Workflows → New → name it "log_lead".

Add nodes in this order:

**Node 1: Webhook (trigger)**
- HTTP Method: POST
- Path: `log-lead` (auto-prefixed by n8n)
- Response Mode: "Using 'Respond to Webhook' Node"

**Node 2: Google Sheets — Get Rows** (to count existing rows for lead_id generation)
- Operation: Read Rows
- Document: CallCover Ops
- Sheet: leads

**Node 3: Function — Generate lead_id**
```javascript
const rowCount = $input.all().length;
const leadId = `LEAD-${String(rowCount + 1).padStart(3, '0')}`;
const body = $('Webhook').first().json.body;
return [{
  lead_id: leadId,
  timestamp: new Date().toISOString(),
  caller_phone: body.caller_phone,
  name: body.name,
  business_name: body.business_name,
  trade: body.trade,
  suburb: body.suburb,
  status: 'new',
  booking_slot: '',
  calendar_event_id: '',
  notes: ''
}];
```

**Node 4: Google Sheets — Append**
- Operation: Append Row
- Document: CallCover Ops
- Sheet: leads
- Map all fields from previous node

**Node 5: Respond to Webhook**
- Response Body: `{"success": true, "lead_id": "{{ $('Function').first().json.lead_id }}"}`
- Status Code: 200

- [ ] **Step 3: Activate the workflow**

Toggle "Active" in the top-right.

- [ ] **Step 4: Export the workflow JSON**

Workflow menu (top-right "..." or three-dot menu) → Download → save as `n8n-workflows/01-log-lead.json`.

- [ ] **Step 5: Write the test script**

Create `tests/test-log-lead.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail
source .env

# Webhook URL: get this from n8n UI's Webhook node ("Production URL")
WEBHOOK_URL="${N8N_BASE_URL}/webhook/log-lead"

curl -sS -X POST "$WEBHOOK_URL" \
  -H "Content-Type: application/json" \
  -d '{
    "caller_phone": "+61412345678",
    "name": "Test Tradie",
    "business_name": "Test Plumbing Co",
    "trade": "plumber",
    "suburb": "Newtown"
  }'
echo
```

```bash
chmod +x tests/test-log-lead.sh
```

- [ ] **Step 6: Run the test, verify failure first if not yet built**

If you ran this before activating, you'd get a 404. Activating the workflow makes it available.

```bash
./tests/test-log-lead.sh
```

Expected: `{"success": true, "lead_id": "LEAD-001"}` (or higher number if test rows exist).

- [ ] **Step 7: Verify the sheet was updated**

Open the `leads` tab. Should show a new row with the test data.

- [ ] **Step 8: Commit**

```bash
git add n8n-workflows/01-log-lead.json tests/test-log-lead.sh
git commit -m "feat: add log_lead workflow + test"
```

---

### Task 2.7: Build n8n workflow — `check_availability`

**Files:**
- Create: `n8n-workflows/02-check-availability.json`
- Create: `tests/test-check-availability.sh`

- [ ] **Step 1: Success criterion**

POST `{ "from_date": "2026-04-28", "days_ahead": 14 }` returns `{ "slots": ["Tuesday April 28 at 2:00pm AEST", ...] }` with up to 5 open 20-min slots in business hours (Mon-Fri 9am-5pm AEST), filtering out anything overlapping a Google Calendar event.

- [ ] **Step 2: Build the workflow in n8n**

**Node 1: Webhook**
- POST, path: `check-availability`, response mode: respond-via-node

**Node 2: Function — Build candidate slots**
```javascript
const body = $input.first().json.body;
const fromDate = body.from_date ? new Date(body.from_date) : new Date(Date.now() + 86400000);
const daysAhead = Math.min(body.days_ahead || 14, 30);

const slots = [];
for (let d = 0; d < daysAhead; d++) {
  const day = new Date(fromDate);
  day.setUTCDate(day.getUTCDate() + d);
  const dow = day.getUTCDay(); // 0=Sun, 6=Sat
  if (dow === 0 || dow === 6) continue;
  // Generate 20-min slots between 9:00 and 17:00 AEST (UTC+10)
  for (let hour = 9; hour < 17; hour++) {
    for (let min = 0; min < 60; min += 20) {
      const slotStart = new Date(day);
      slotStart.setUTCHours(hour - 10, min, 0, 0); // AEST -> UTC
      const slotEnd = new Date(slotStart.getTime() + 20 * 60000);
      slots.push({
        start_iso: slotStart.toISOString(),
        end_iso: slotEnd.toISOString()
      });
    }
  }
}
return slots.map(s => ({ json: s }));
```

**Node 3: Google Calendar — Get Many Events**
- Calendar: primary
- Time Min: today
- Time Max: today + 30 days
- Single events: true

**Node 4: Function — Filter overlapping slots**
```javascript
const slots = $('Function').all().map(item => item.json);
const events = $('Google Calendar').all().map(item => item.json);

function fmt(iso) {
  const d = new Date(iso);
  const opts = { weekday:'long', month:'long', day:'numeric', hour:'numeric', minute:'2-digit', timeZone:'Australia/Sydney' };
  return new Intl.DateTimeFormat('en-AU', opts).format(d) + ' AEST';
}

const free = slots.filter(s => {
  const sStart = new Date(s.start_iso).getTime();
  const sEnd = new Date(s.end_iso).getTime();
  return !events.some(e => {
    const eStart = new Date(e.start.dateTime || e.start.date).getTime();
    const eEnd = new Date(e.end.dateTime || e.end.date).getTime();
    return eStart < sEnd && eEnd > sStart;
  });
}).slice(0, 5);

return [{
  json: {
    slots: free.map(s => ({ iso: s.start_iso, human: fmt(s.start_iso) }))
  }
}];
```

**Node 5: Respond to Webhook**
- Body: `{{ $json }}`

- [ ] **Step 3: Activate, export, write test**

```bash
# tests/test-check-availability.sh
#!/usr/bin/env bash
set -euo pipefail
source .env
curl -sS -X POST "$N8N_BASE_URL/webhook/check-availability" \
  -H "Content-Type: application/json" \
  -d '{"from_date": "2026-04-28", "days_ahead": 14}' | jq .
echo
```

```bash
chmod +x tests/test-check-availability.sh
```

- [ ] **Step 4: Run it**

```bash
./tests/test-check-availability.sh
```

Expected: JSON with `slots` array of up to 5 entries, each having `iso` and `human` fields.

- [ ] **Step 5: Add a real calendar event and re-run**

Block out one of the suggested slots in Google Calendar, re-run the test. That slot should disappear from the response.

- [ ] **Step 6: Commit**

```bash
git add n8n-workflows/02-check-availability.json tests/test-check-availability.sh
git commit -m "feat: add check_availability workflow + test"
```

---

### Task 2.8: Build n8n workflow — `book_meeting`

**Files:**
- Create: `n8n-workflows/03-book-meeting.json`
- Create: `tests/test-book-meeting.sh`

- [ ] **Step 1: Success criterion**

POST with lead_id, slot_iso, caller details. Response: success + calendar_event_id. Side effects:
1. Calendar event created with Google Meet link
2. `leads` sheet row updated (status=booked, booking_slot, calendar_event_id)
3. Two SMS sent (caller confirmation + Vyas notification)

- [ ] **Step 2: Build the workflow**

**Node 1: Webhook**
- POST, path: `book-meeting`, respond-via-node

**Node 2: Function — Format slot**
```javascript
const body = $input.first().json.body;
const slotIso = body.slot_iso;
const slotEndIso = new Date(new Date(slotIso).getTime() + 20 * 60000).toISOString();
const opts = { weekday:'long', month:'long', day:'numeric', hour:'numeric', minute:'2-digit', timeZone:'Australia/Sydney' };
const slotHuman = new Intl.DateTimeFormat('en-AU', opts).format(new Date(slotIso)) + ' AEST';
return [{
  json: { ...body, slot_end_iso: slotEndIso, slot_human: slotHuman }
}];
```

**Node 3: Google Calendar — Create Event**
- Calendar: primary
- Summary: `CallCover demo — {{ $json.name }} ({{ $json.business_name }})`
- Description: `Lead ID: {{ $json.lead_id }}\nTrade: {{ $json.trade }}\nSuburb: {{ $json.suburb }}\nMobile: {{ $json.caller_phone }}`
- Start: `{{ $json.slot_iso }}`
- End: `{{ $json.slot_end_iso }}`
- Conferencing: Google Meet
- Attendees: `<YOUR_GOOGLE_EMAIL>`

**Node 4: Google Sheets — Update Row**
- Document: CallCover Ops
- Sheet: leads
- Match: `lead_id` = `{{ $('Function').first().json.lead_id }}`
- Update: `status` = "booked", `booking_slot` = `{{ $('Function').first().json.slot_iso }}`, `calendar_event_id` = `{{ $('Google Calendar').first().json.id }}`

**Node 5: HTTP Request — MobileMessage SMS to caller**
- Method: POST
- URL: `https://api.mobilemessage.com.au/v1/messages`
- Authentication: Generic Credential Type → HTTP Basic Auth → "MobileMessage"
- Send Headers: `Content-Type: application/json`
- Send Body: JSON
- Body:
```json
{
  "messages": [{
    "to": "={{ $('Function').first().json.caller_phone }}",
    "message": "=Hi {{ $('Function').first().json.name }}, your CallCover demo is booked for {{ $('Function').first().json.slot_human }}. Vyas will call this number then. Reply CANCEL or email vyas@callcover.com.au to reschedule.",
    "sender": "CallCover"
  }]
}
```

**Node 6: HTTP Request — MobileMessage SMS to Vyas**
- Method: POST
- URL: `https://api.mobilemessage.com.au/v1/messages`
- Authentication: same "MobileMessage" credential
- Send Body: JSON
- Body:
```json
{
  "messages": [{
    "to": "VYAS_MOBILE_FROM_ENV",
    "message": "=NEW BOOKING: {{ $('Function').first().json.name }} ({{ $('Function').first().json.trade }}, {{ $('Function').first().json.business_name }}, {{ $('Function').first().json.suburb }}). {{ $('Function').first().json.slot_human }}. Mobile: {{ $('Function').first().json.caller_phone }}.",
    "sender": "CallCover"
  }]
}
```

(Replace `VYAS_MOBILE_FROM_ENV` with your actual mobile in E.164 format, e.g. `+61412345678`. Or use n8n's environment variable feature `={{ $env.VYAS_MOBILE }}` if you've set it as an n8n env var.)

**Node 7: Respond to Webhook**
- Body: `{ "success": true, "calendar_event_id": "{{ $('Google Calendar').first().json.id }}" }`

- [ ] **Step 3: Activate, export, write test**

```bash
# tests/test-book-meeting.sh
#!/usr/bin/env bash
set -euo pipefail
source .env

# Use a slot that exists in the future. Adjust as needed.
SLOT_ISO=$(date -v+1d -u +"%Y-%m-%dT04:00:00Z")  # tomorrow 14:00 AEST

curl -sS -X POST "$N8N_BASE_URL/webhook/book-meeting" \
  -H "Content-Type: application/json" \
  -d "$(cat <<EOF
{
  "lead_id": "LEAD-001",
  "slot_iso": "$SLOT_ISO",
  "caller_phone": "$VYAS_MOBILE",
  "name": "Test Tradie",
  "business_name": "Test Plumbing Co",
  "trade": "plumber",
  "suburb": "Newtown"
}
EOF
)" | jq .
```

(NB: `date -v+1d` is macOS syntax. On Linux: `date -d "+1 day" -u +"%Y-%m-%dT04:00:00Z"`.)

```bash
chmod +x tests/test-book-meeting.sh
```

- [ ] **Step 4: Pre-condition — ensure LEAD-001 exists**

Run `./tests/test-log-lead.sh` first to create the lead, OR manually add a LEAD-001 row to the sheet.

- [ ] **Step 5: Run book test**

```bash
./tests/test-book-meeting.sh
```

Expected:
- 200 response with `success: true` and `calendar_event_id`
- Calendar event created tomorrow at 2pm AEST (or whatever slot)
- `leads` sheet row LEAD-001 updated
- 2 SMS arrive on your phone (since we used VYAS_MOBILE for both)

- [ ] **Step 6: Commit**

```bash
git add n8n-workflows/03-book-meeting.json tests/test-book-meeting.sh
git commit -m "feat: add book_meeting workflow + test"
```

---

### Task 2.9: Build n8n workflow — `end_of_call_report`

**Files:**
- Create: `n8n-workflows/04-end-of-call-report.json`
- Create: `tests/test-end-of-call.sh`

- [ ] **Step 1: Success criterion**

POST a Vapi-shaped end-of-call payload → row appended to `call_log` sheet.

- [ ] **Step 2: Build the workflow**

**Node 1: Webhook**
- POST, path: `end-of-call-report`, respond-via-node

**Node 2: Function — Parse Vapi payload**
```javascript
const payload = $input.first().json.body;
const msg = payload.message || {};
const call = msg.call || {};
const analysis = msg.analysis || {};
const sd = analysis.structuredData || {};

return [{
  json: {
    call_id: call.id || 'unknown',
    timestamp: call.startedAt || new Date().toISOString(),
    caller_phone: msg.customer?.number || '',
    duration_sec: msg.durationSeconds || 0,
    summary: analysis.summary || '',
    outcome: sd.outcome || 'UNKNOWN',
    lead_id: sd.lead_id || '',
    transcript_url: msg.recordingUrl || ''
  }
}];
```

**Node 3: Google Sheets — Append Row**
- Document: CallCover Ops
- Sheet: call_log
- Map all fields

**Node 4: Respond to Webhook**
- Body: `{"received": true}`
- Status: 200

- [ ] **Step 3: Activate, export, write test**

```bash
# tests/test-end-of-call.sh
#!/usr/bin/env bash
set -euo pipefail
source .env
curl -sS -X POST "$N8N_BASE_URL/webhook/end-of-call-report" \
  -H "Content-Type: application/json" \
  -d '{
    "message": {
      "call": { "id": "test-call-123", "startedAt": "2026-04-24T10:00:00Z" },
      "customer": { "number": "+61412345678" },
      "durationSeconds": 180,
      "recordingUrl": "https://vapi.ai/recordings/test.mp3",
      "analysis": {
        "summary": "Test caller asked about pricing and booked a demo.",
        "structuredData": {
          "outcome": "BOOKED",
          "lead_id": "LEAD-001"
        }
      }
    }
  }' | jq .
```

```bash
chmod +x tests/test-end-of-call.sh
./tests/test-end-of-call.sh
```

Expected: `{"received": true}` and a new row in `call_log`.

- [ ] **Step 4: Commit**

```bash
git add n8n-workflows/04-end-of-call-report.json tests/test-end-of-call.sh
git commit -m "feat: add end_of_call_report workflow + test"
```

---

### Task 2.9b: Build n8n workflow — `reminder_sms` (cron)

**Files:**
- Create: `n8n-workflows/05-reminder-sms.json`

- [ ] **Step 1: Success criterion**

A scheduled workflow runs every 15 min, finds CallCover demo events scheduled in ~2 hours, and sends the caller an SMS reminder.

- [ ] **Step 2: Build the workflow**

**Node 1: Schedule Trigger**
- Mode: Every 15 minutes

**Node 2: Function — Calculate window**
```javascript
const now = new Date();
const fromTime = new Date(now.getTime() + 1 * 60 * 60 * 1000 + 45 * 60 * 1000); // +1h45m
const toTime = new Date(now.getTime() + 2 * 60 * 60 * 1000 + 15 * 60 * 1000);   // +2h15m
return [{ json: { from_iso: fromTime.toISOString(), to_iso: toTime.toISOString() } }];
```

**Node 3: Google Calendar — Get Many Events**
- Time Min: `{{ $json.from_iso }}`
- Time Max: `{{ $json.to_iso }}`
- Single events: true

**Node 4: Filter — only CallCover demo events**
- Condition: event summary starts with "CallCover demo"

**Node 5: Google Sheets — Read leads**
- Read all rows; we'll match on calendar_event_id

**Node 6: Function — Match + decide who needs reminder**
```javascript
const events = $('Google Calendar').all().map(i => i.json);
const leads = $('Google Sheets').all().map(i => i.json);
const tasks = [];
for (const ev of events) {
  const lead = leads.find(l => l.calendar_event_id === ev.id);
  if (!lead) continue;
  if (lead.reminder_sent === 'TRUE' || lead.reminder_sent === true) continue;
  tasks.push({
    lead_id: lead.lead_id,
    caller_phone: lead.caller_phone,
    name: lead.name,
    slot_iso: ev.start.dateTime,
    slot_human: new Intl.DateTimeFormat('en-AU', {
      weekday:'long', month:'long', day:'numeric', hour:'numeric', minute:'2-digit',
      timeZone:'Australia/Sydney'
    }).format(new Date(ev.start.dateTime)) + ' AEST'
  });
}
return tasks.map(t => ({ json: t }));
```

**Node 7: HTTP Request — Send reminder SMS via MobileMessage**
- Loop: per item from previous node
- POST `https://api.mobilemessage.com.au/v1/messages` with Basic Auth (MobileMessage cred)
- Body:
```json
{
  "messages": [{
    "to": "={{ $json.caller_phone }}",
    "message": "=Reminder: your CallCover demo with Vyas is at {{ $json.slot_human }} (about 2 hours from now). Reply C to confirm, R to reschedule.",
    "sender": "<YOUR_SMS_SENDER_NUMBER>"
  }]
}
```

**Node 8: Google Sheets — Update Row**
- Match: `lead_id` = `{{ $json.lead_id }}`
- Set `reminder_sent` = TRUE

- [ ] **Step 3: Activate, export, manual test**

To verify: book a demo for ~2h from now, wait for the cron to fire, confirm SMS arrives + sheet flag flips.

```bash
git add n8n-workflows/05-reminder-sms.json
git commit -m "feat: add reminder_sms cron workflow"
```

---

### Task 2.10: Set up MCP Server Trigger

**Files:**
- Create: `n8n-workflows/00-mcp-server-trigger.json`

- [ ] **Step 1: Success criterion**

A single MCP Server Trigger node exposes 3 sub-workflows as tools (log_lead, check_availability, book_meeting). Vapi will connect to its production URL via SSE. The `reminder_sms` workflow runs on its own cron and is NOT exposed via MCP. The `transfer_to_vyas` is Vapi-native (not in n8n). The `end_of_call_report` workflow is invoked via Vapi's server webhook (not MCP).

- [ ] **Step 2: Build it**

In n8n: New workflow → name "MCP Server".

**Node 1: MCP Server Trigger**
- Tool calls (subworkflows): add 4 tools, each pointing to one of the workflows you built
  - `log_lead` → calls workflow `log_lead`, description: "Log a new caller lead with name, business, trade, suburb. Call this AFTER capturing all 4 basic fields. Returns lead_id."
  - `check_availability` → workflow `check_availability`, description: "Get next 5 open 20-min slots in Vyas's calendar. Call before pitching booking. Optional from_date and days_ahead."
  - `book_meeting` → workflow `book_meeting`, description: "Book a discovery call. Requires lead_id, slot_iso (from check_availability), caller_phone, name, business_name."
  - `end_of_call_report` → NOT exposed as a tool; this is called via Vapi server webhook, not MCP

So actually: **3 MCP tools, not 4.** `end_of_call_report` is configured separately in Vapi as a server webhook.

- [ ] **Step 3: Activate**

Toggle Active. Note the production URL — it will look like `https://callcover.app.n8n.cloud/mcp/{some-id}/sse`.

Save to `.env`:
```bash
N8N_MCP_PRODUCTION_URL=https://callcover.app.n8n.cloud/mcp/your-id/sse
```

- [ ] **Step 4: Verify with curl**

```bash
source .env
curl -sS -H "Authorization: Bearer $N8N_API_KEY" "$N8N_MCP_PRODUCTION_URL" | head -20
```

Expected: SSE stream initiates (you'll see `event: ...` lines or it may hang because SSE is long-lived; cancel after 2 seconds).

If you get 401, the API key isn't set up to authorize this MCP endpoint. Use a fresh n8n API key from settings.

- [ ] **Step 5: Export and commit**

```bash
git add n8n-workflows/00-mcp-server-trigger.json
git commit -m "feat: add MCP server trigger exposing 3 tools"
```

---

## Phase 3: Voice Front-End (Vapi) (1–2 hours)

### Task 3.1: Sign up for Vapi and provision number

- [ ] **Step 1: Sign up**

https://dashboard.vapi.ai → sign up with Vyas's email.

- [ ] **Step 2: Get API key**

Vapi → API Keys → create one. Save:
```bash
VAPI_API_KEY=...
```

- [ ] **Step 3: Provision an AU phone number**

Phone Numbers → Buy → filter Australia. If none available, fall back to:
- Buy a Vapi-supported provider number (Twilio Free Tier, Telnyx etc.) → import to Vapi (Phone Numbers → Import)

Save the number ID:
```bash
VAPI_PHONE_NUMBER_ID=...
```

---

### Task 3.2: Upload KB PDF to Vapi Files

- [ ] **Step 1: Verify the PDF exists**

```bash
ls -lh kb/callcover-kb-v1.pdf
```

- [ ] **Step 2: Upload via dashboard**

Vapi → Files → Upload → select `kb/callcover-kb-v1.pdf`. Note the file ID.

- [ ] **Step 3: Save file ID**

```bash
VAPI_KB_FILE_ID=...
```

(Add this line to `.env`.)

---

### Task 3.3: Create Vapi assistant config

**Files:**
- Create: `vapi/assistant-config.json`

- [ ] **Step 1: Build the config**

```json
{
  "name": "Maya - CallCover",
  "model": {
    "provider": "openai",
    "model": "gpt-4.1",
    "temperature": 0.5,
    "maxTokens": 100,
    "messages": [
      {
        "role": "system",
        "content": "PASTE_SYSTEM_PROMPT_HERE"
      }
    ],
    "tools": [
      {
        "type": "mcp",
        "name": "n8n",
        "server": {
          "url": "PLACEHOLDER_MCP_URL",
          "headers": {
            "Authorization": "Bearer PLACEHOLDER_N8N_API_KEY"
          }
        },
        "transport": "sse"
      },
      {
        "type": "function",
        "function": {
          "name": "endCall",
          "description": "End the call when done"
        }
      }
    ],
    "knowledgeBase": {
      "fileIds": ["PLACEHOLDER_KB_FILE_ID"]
    }
  },
  "voice": {
    "provider": "11labs",
    "voiceId": "REPLACE_WITH_PREFERRED_VOICE_ID",
    "model": "eleven_turbo_v2_5",
    "stability": 0.5,
    "similarityBoost": 0.75,
    "style": 0.3,
    "speed": 1.05
  },
  "transcriber": {
    "provider": "deepgram",
    "model": "nova-2",
    "language": "en-AU"
  },
  "firstMessage": "Hi, this is Maya from CallCover — quick heads up, I'm an AI receptionist. You called about our service for tradies. Can I grab your name?",
  "endCallMessage": "Thanks for calling CallCover. Talk soon.",
  "endCallPhrases": ["bye", "goodbye", "thanks see you"],
  "serverUrl": "PLACEHOLDER_END_OF_CALL_WEBHOOK_URL",
  "serverMessages": ["end-of-call-report"],
  "analysisPlan": {
    "summaryPrompt": "Summarise the call in 2-3 sentences. Focus on what the caller asked for and what was agreed.",
    "structuredDataPrompt": "Extract: outcome (one of: BOOKED, LEAD-ONLY, HANGUP, NOT-FIT) and lead_id (the LEAD-XXX returned by log_lead during the call, or empty string if none).",
    "structuredDataSchema": {
      "type": "object",
      "properties": {
        "outcome": { "type": "string", "enum": ["BOOKED", "LEAD-ONLY", "HANGUP", "NOT-FIT"] },
        "lead_id": { "type": "string" }
      },
      "required": ["outcome", "lead_id"]
    }
  },
  "silenceTimeoutSeconds": 30,
  "maxDurationSeconds": 600
}
```

- [ ] **Step 2: Pick an ElevenLabs voice**

Browse https://elevenlabs.io/voice-library — find a female AU/UK accent voice that sounds warm and clear. Recommended starts: "Charlotte", "Bella" (US), or any "Maya"-named voice. Note the voice ID.

Update the JSON `voiceId` field.

- [ ] **Step 3: Substitute placeholders**

Replace placeholders manually OR with sed:

```bash
# (Mac/Linux compatible)
SYSTEM_PROMPT=$(cat prompts/maya-system-prompt-v1.md | python3 -c "import sys,json; print(json.dumps(sys.stdin.read())[1:-1])")

# Then manually paste $SYSTEM_PROMPT into the JSON, OR:
# Use jq to assemble cleanly
jq --arg prompt "$(cat prompts/maya-system-prompt-v1.md)" \
   --arg mcp "$N8N_MCP_PRODUCTION_URL" \
   --arg apikey "$N8N_API_KEY" \
   --arg kbid "$VAPI_KB_FILE_ID" \
   --arg webhook "$N8N_BASE_URL/webhook/end-of-call-report" \
   '.model.messages[0].content = $prompt
   | .model.tools[0].server.url = $mcp
   | .model.tools[0].server.headers.Authorization = ("Bearer " + $apikey)
   | .model.knowledgeBase.fileIds = [$kbid]
   | .serverUrl = $webhook' \
   vapi/assistant-config.json > vapi/assistant-config.deploy.json
```

- [ ] **Step 4: Commit the template**

```bash
git add vapi/assistant-config.json
git commit -m "feat: add Vapi assistant config template"
```

(Don't commit the `.deploy.json` — it has secrets.)

---

### Task 3.4: Deploy the assistant via Vapi REST API

**Files:**
- Create: `vapi/deploy-assistant.sh`

- [ ] **Step 1: Write the deploy script**

```bash
#!/usr/bin/env bash
set -euo pipefail
source .env

CONFIG_FILE="vapi/assistant-config.deploy.json"

if [ ! -f "$CONFIG_FILE" ]; then
  echo "ERROR: $CONFIG_FILE missing. Run the jq substitution from Task 3.3 first."
  exit 1
fi

# Create assistant
RESPONSE=$(curl -sS -X POST "https://api.vapi.ai/assistant" \
  -H "Authorization: Bearer $VAPI_API_KEY" \
  -H "Content-Type: application/json" \
  -d @"$CONFIG_FILE")

ASSISTANT_ID=$(echo "$RESPONSE" | jq -r .id)

if [ "$ASSISTANT_ID" = "null" ] || [ -z "$ASSISTANT_ID" ]; then
  echo "ERROR: Could not create assistant. Response:"
  echo "$RESPONSE" | jq .
  exit 1
fi

echo "Assistant created: $ASSISTANT_ID"
echo "Save this to .env as VAPI_ASSISTANT_ID=$ASSISTANT_ID"
```

```bash
chmod +x vapi/deploy-assistant.sh
```

- [ ] **Step 2: Run it**

```bash
./vapi/deploy-assistant.sh
```

Expected: assistant ID printed. Save to `.env`:
```bash
VAPI_ASSISTANT_ID=...
```

- [ ] **Step 3: Verify in dashboard**

Vapi → Assistants → confirm "Maya - CallCover" exists with all the right settings.

- [ ] **Step 4: Commit**

```bash
git add vapi/deploy-assistant.sh
git commit -m "feat: add Vapi assistant deploy script"
```

---

### Task 3.5: Assign phone number to assistant

- [ ] **Step 1: In Vapi dashboard**

Phone Numbers → click your AU number → Inbound Settings → Assistant: "Maya - CallCover" → Save.

- [ ] **Step 2: Verify**

The number should now show "Assigned to: Maya - CallCover" in the list.

---

## Phase 4: Test & Iterate (3–6 hours)

### Task 4.1: Make a happy-path test call

- [ ] **Step 1: Define success**

You call the number. Maya answers, you go through the full flow (greet → capture → qualify → some Q&A → book), confirm via SMS + calendar event.

- [ ] **Step 2: Call**

Pick up your phone. Dial the Vapi AU number.

- [ ] **Step 3: Walk through the script**

Say things like:
- "Hi, my name is Test, my business is Test Plumbing, I'm a plumber, I'm in Newtown"
- "I get about 30 calls a day, miss maybe 10"
- "How much does it cost?" (test KB query)
- "Yeah let's book a time"
- Pick a slot

- [ ] **Step 4: Verify side effects**

After the call:
- [ ] SMS arrived on your phone (booking confirmation)
- [ ] SMS arrived on your phone again (Vyas notification — same number for testing)
- [ ] Google Calendar has the new event with Google Meet link
- [ ] `leads` sheet has a new row, status=booked
- [ ] `call_log` sheet has a new row, outcome=BOOKED, with summary

If any of these fail, debug the corresponding workflow.

- [ ] **Step 5: Listen to the recording**

Vapi → Calls → click the call → listen. Note any awkward pacing, weird voice transitions, or prompt drift.

---

### Task 4.2: Test the no-book path

- [ ] **Step 1: Call the number**

Go through capture + qualify + a few questions. Then say "I'll think about it" or "Not for me".

- [ ] **Step 2: Verify**

- [ ] Maya politely ends the call without pushing
- [ ] `leads` sheet has the row with status=new (not booked)
- [ ] `call_log` shows outcome=LEAD-ONLY
- [ ] No calendar event created
- [ ] No SMS sent (because no booking)

---

### Task 4.3: Test the hostile/wrong-number path

- [ ] **Step 1: Call**

When asked for your name, say "Wrong number, sorry."

- [ ] **Step 2: Verify**

- [ ] Maya thanks them, ends call
- [ ] `call_log` shows outcome=HANGUP
- [ ] No lead row created (because she ended before capture completed)

---

### Task 4.4: Test KB Q&A coverage

- [ ] **Step 1: Make a call and stress-test the KB**

Ask:
- "How much does it cost?" (expects: $300/week)
- "Will it sound robotic?" (expects: "you're talking to it now")
- "What if I want to cancel?" (expects: no lock-in)
- "Do you handle gas?" (expects: yes if specified)
- "Can my customers tell it's AI?" (expects: discloses upfront)

- [ ] **Step 2: Verify each answer is accurate**

Listen to the recording. If Maya hallucinates or misquotes, the KB query isn't matching well.

**Important debug step if hallucinations happen:** Confirm Vapi's KB is actually being queried. Check:
- Vapi → Calls → click the call → Tool Calls panel — did you see `default_query` invocations?
- If NO: the KB file isn't attached or the model wasn't told to use it. Verify `model.knowledgeBase.fileIds` in the assistant config has the right file ID, and that the system prompt's KB QUERY EXAMPLES section is intact.
- If YES but answers are wrong: the KB content needs sharper section headers / clearer phrasing. Re-edit `kb/callcover-kb-v1.md`, regenerate PDF, re-upload to Vapi (NEW file ID — update env + redeploy).

---

### Task 4.5: Tune the system prompt

- [ ] **Step 1: Identify issues from the test calls**

Common ones:
- Maya talks too much → reduce maxTokens, add "Keep responses under 12 words"
- Awkward silence on tool calls → ensure filler phrases are in the prompt
- Doesn't disclose AI early enough → reinforce in the rule list
- Misses booking pivot → strengthen Step 5 instructions

- [ ] **Step 2: Edit the prompt**

Update `prompts/maya-system-prompt-v1.md` with refinements.

- [ ] **Step 3: Re-deploy**

Re-run the jq substitution from Task 3.3 + use Vapi API to UPDATE the assistant:

```bash
curl -sS -X PATCH "https://api.vapi.ai/assistant/$VAPI_ASSISTANT_ID" \
  -H "Authorization: Bearer $VAPI_API_KEY" \
  -H "Content-Type: application/json" \
  -d @vapi/assistant-config.deploy.json \
  | jq '{id, updatedAt, model_message: .model.messages[0].content[0:200]}'
```

This prints the assistant ID, the update timestamp, AND the first 200 chars of the system prompt so you can verify the new prompt actually landed (not just that the API returned 200).

- [ ] **Step 4: Make another test call to verify**

Repeat 4.1.

- [ ] **Step 5: Commit prompt revisions**

```bash
git add prompts/maya-system-prompt-v1.md
git commit -m "tune: prompt iteration based on call testing"
```

---

### Task 4.6: Soak-test with 5+ calls

- [ ] **Step 1: Run varied scenarios**

Make 5–10 calls covering:
- Quick "yes book me" caller
- Chatty caller with 5+ questions
- Caller who asks something not in KB
- Caller who tries to negotiate price
- Caller who claims to be a competitor / spam

- [ ] **Step 2: Track issues**

Add a `tests/test-log.md` document where you log: call_id, scenario, what went wrong, severity.

- [ ] **Step 3: Triage**

For each issue, decide:
- Fix in prompt (most common)
- Fix in KB
- Fix in workflow (rare)
- Accept as known limitation for v1

- [ ] **Step 4: Iterate prompt + redeploy until call quality feels right**

---

## Phase 5: Launch Prep (1–3 hours, optional for v1 build but needed for first paying client)

### Task 5.1: Set up Stripe weekly billing product

(Skip until you have a first paying client. Including here for completeness.)

- [ ] **Step 1: Create a Stripe account or login**

https://dashboard.stripe.com

- [ ] **Step 2: Create the product**

Products → Add product:
- Name: CallCover Pro
- Pricing: $300 AUD recurring, billing period: weekly

- [ ] **Step 3: Create a one-time setup product**

Products → Add product:
- Name: CallCover Setup
- Pricing: $300 AUD one-time

- [ ] **Step 4: Generate a payment link**

Payment Links → New → add both line items (setup + first week + recurring weekly). Save the URL — this is what you send new clients.

---

### Task 5.2: Migrate n8n to self-hosted (optional, only when comfortable)

(Defer until trial expires or you want to save the $40/mo. Document only.)

- [ ] **Step 1: Provision Hetzner CX11 (~$5 USD/mo)**

https://www.hetzner.com/cloud → CX11, Ubuntu 22.04.

- [ ] **Step 2: Install n8n via Docker**

SSH in. Install Docker. Run:

```bash
docker volume create n8n_data
docker run -d --restart unless-stopped \
  --name n8n -p 5678:5678 \
  -e N8N_HOST=your-domain.com \
  -e WEBHOOK_URL=https://your-domain.com \
  -e N8N_PROTOCOL=https \
  -v n8n_data:/home/node/.n8n \
  docker.n8n.io/n8nio/n8n
```

- [ ] **Step 3: Set up reverse proxy (Caddy or nginx + Let's Encrypt)**

Public HTTPS endpoint required for Vapi MCP.

- [ ] **Step 4: Re-import all workflow JSONs**

Workflows → Import from File → upload each n8n-workflows/*.json.

- [ ] **Step 5: Update credentials**

Recreate Google Calendar, Sheets, and MobileMessage HTTP Basic Auth creds. n8n credentials are encrypted — you can't transfer them, you re-create.

- [ ] **Step 6: Update `.env`**

```bash
N8N_BASE_URL=https://your-domain.com
N8N_MCP_PRODUCTION_URL=https://your-domain.com/mcp/your-id/sse
N8N_API_KEY=new-key-from-self-hosted
```

- [ ] **Step 7: Update the Vapi assistant config**

Re-run Task 3.4 deploy script with new env values to point Vapi at the new MCP URL.

- [ ] **Step 8: Test end-to-end**

Make a test call. If it works, cancel the n8n Cloud trial.

---

### Task 5.3: Launch the Meta ad campaign

- [ ] **Step 1: Set up Meta Business Manager + Ad Account**

(Out of scope for build plan; see Meta Ads docs.)

- [ ] **Step 2: Targeting**

- Geo: NSW + VIC
- Interests: small business owner, tradesperson, plumbing, business owners
- Job titles (LinkedIn — separate platform): plumber, business owner, owner-operator
- Age: 28–60
- Gender: all

- [ ] **Step 3: Creative**

- Hook: "Stop losing $400 jobs to voicemail"
- CTA: "Call now to hear our AI in action — [number]"
- Mention: "$300/week. One job pays for the week."

- [ ] **Step 4: Budget and monitor**

Start at $50 AUD/day. Monitor cost-per-call and demo bookings via the `call_log` sheet.

---

## Definition of Done (v1)

The plan is "done" when ALL of these are true:

- [ ] All 4 n8n workflows live and tested via curl
- [ ] MCP server trigger active and reachable
- [ ] Vapi assistant Maya created with the system prompt + KB + 3 MCP tools
- [ ] Phone number assigned, end-of-call webhook configured
- [ ] At least 10 test calls made covering all branches
- [ ] All side effects verified (SMS, Calendar, Sheets) from real calls
- [ ] System prompt iterated at least twice based on real call recordings
- [ ] No critical bugs in the test log
- [ ] Vyas can call the number and have a clean conversation that books a meeting

Once DoD met: launch ads (Phase 5.3) and watch the lead flow.

---

## Out of scope for v1 (deferred)

These are tracked in the spec §1 + §15:
- Reschedule / cancel flows
- Existing-caller lookup
- Multi-tenant config (per-client switching)
- Trade software integrations (ServiceM8, Tradify)
- Reminder SMS (v1.1 — scheduled cron workflow)
- Outbound calling
- Multi-language

The actual product CallCover sells (the trades-bot for plumbers) is a separate spec to be written after 3–5 paying clients close on v1.
