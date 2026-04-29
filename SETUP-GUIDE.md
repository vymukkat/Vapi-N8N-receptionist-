# Setup Guide — Build Your AI Voice Receptionist

This guide walks you through building the same AI voice receptionist that runs CallCover. Follow it linearly. Total time: **2–4 hours of your time** (most automation is handled by Claude Code; you provide credentials and do a few UI clicks).

---

## What you'll have at the end

A working AI voice receptionist that:
- Answers a phone number you control
- Captures caller details into a Google Sheet
- Books meetings into your Google Calendar
- Sends SMS confirmations to the caller and to you
- Handles common questions from a knowledge base
- Costs ~$0.50 per 4-minute call to operate

---

## Prerequisites

Things you'll need ready before starting:

- [ ] **Email address** — for account signups
- [ ] **A mobile phone** — to receive test SMS
- [ ] **A Google account** — for Calendar + Sheets
- [ ] **Credit card** — for paid services (n8n Starter: €24/mo, Vapi: pay-as-you-go starting ~$5)
- [ ] **Australian Business Number (ABN)** — optional but recommended (free at abr.gov.au, 15 min)
- [ ] **Photo ID** — needed if you want an Australian phone number via Twilio

---

## Step 1: Open this repo in Claude Code

```bash
git clone <repo-url> my-receptionist
cd my-receptionist
claude
```

Claude Code will read `CLAUDE.md` automatically and start guiding you. It'll ask discovery questions about your business — answer those first. Don't skip ahead.

---

## Step 2: Account signups (~30 min, in parallel)

Open these in tabs:

### Vapi (voice front-end)
- https://dashboard.vapi.ai
- Sign up, verify email
- API Keys → create a private key
- Save the key — you'll paste it when Claude asks

### n8n Cloud (backend)
- https://app.n8n.cloud
- Sign up — pick a workspace name (e.g. `mybiz`)
- **Upgrade to Starter plan** (€24/mo) — required for API access. Without this, the build won't work.
- Settings → n8n API → Create API key (select all scopes, set 7-day expiry)
- Note your workspace URL (e.g. `https://mybiz.app.n8n.cloud`)

### MobileMessage (SMS — AU only)
*Skip if you're not in Australia — see "Non-AU SMS providers" below.*
- https://mobilemessage.com.au
- Sign up
- API → note your username + API password (treat password as a token)
- Buy ~$10 in credits (covers ~500 SMS)

### Twilio (for AU phone number)
*Skip for now if you want to test with a US number first.*
- https://twilio.com → sign up
- Australia is regulated → you'll need an "AU End User Bundle"
- Numbers → Regulatory Compliance → Bundles → Create
  - Pick: Australian Local OR Mobile, Individual end-user
  - Upload passport + driver's licence
  - Submit (1–3 days for approval)
- Account → API keys & tokens — note Account SID + Auth Token

---

## Step 3: Tell Claude your credentials

Once Claude asks for them, paste each value when prompted. Claude saves them to `.env` (which is gitignored).

```
.env values you'll provide:
VAPI_API_KEY
N8N_API_KEY, N8N_BASE_URL
MOBILEMESSAGE_USERNAME, MOBILEMESSAGE_PASSWORD (or your SMS provider's equivalent)
OWNER_MOBILE (your phone in E.164 format, e.g. +61412345678)
OWNER_EMAIL (your email)
```

**Security note:** rotate ALL these credentials after the build is complete. Pasting in chat means they're in transcript history.

---

## Step 4: Tell Claude about your business

Claude will ask discovery questions. Answer honestly. The system prompt + KB are written based on these answers — if you mislead Claude, the bot will mislead callers.

Typical questions:
- Business name + bot name
- Industry / what you sell
- Who calls you (existing customers vs. new leads)
- Goal of the call (book a meeting? capture lead? handle service requests?)
- Pricing / value props the bot should communicate
- Common objections you face

Claude rewrites `prompts/<bot>-system-prompt-v1.md` and `kb/<bot>-kb-v1.md` based on your answers.

---

## Step 5: Google setup (5 min UI tasks — Claude can't automate)

### Create the operations Google Sheet
1. Go to https://sheets.google.com
2. New sheet, name it `<Yourbiz> Ops`
3. Tab 1: rename to `leads`. Paste headers from `data/callcover-ops-leads.csv` row 1
4. Tab 2 (click `+` at bottom): rename to `call_log`. Paste headers from `data/callcover-ops-call-log.csv` row 1
5. Copy the Sheet ID from the URL (`docs.google.com/spreadsheets/d/SHEET_ID_HERE/edit`)
6. Paste in chat — Claude saves to `.env`

### Set up Google credentials in n8n
This requires browser OAuth that can't be automated.

1. Open https://YOUR-WORKSPACE.app.n8n.cloud/home/credentials
2. Click **Create credential**
3. Search "Google Calendar OAuth2 API" → click → "Sign in with Google" → authorise
4. Repeat for "Google Sheets OAuth2 API"
5. Tell Claude when both are done — Claude lists them via API to grab the IDs

---

## Step 6: SMS credential (Claude does this via API)

Claude creates the MobileMessage HTTP Basic Auth credential in n8n via API call. Nothing for you to do.

---

## Step 7: Build n8n workflows (Claude runs this)

```bash
python3 n8n-workflows/build.py
```

Deploys 5 workflows:
- `log_lead` — captures caller details, dedup by phone
- `check_availability` — returns open calendar slots
- `book_meeting` — creates calendar event + sends SMS
- `end_of_call_report` — logs call summary
- `reminder_sms` — sends T-2h reminder before booked meetings

Claude will also test each one with curl to verify they're working.

---

## Step 8: Phone number (Claude or you, depending on choice)

### Option A: Vapi US number (instant, for testing)
Claude provisions via API. ~$2/mo. International call charges apply when you dial it from outside US.

### Option B: AU number via Twilio (1–3 days for regulatory approval)
1. Wait for your bundle to show `twilio-approved`
2. Twilio → Buy a number → Australia → Local or Mobile → click Buy
3. Tell Claude the number + Account SID + Auth Token
4. Claude imports to Vapi via `/phone-number/import` and assigns the assistant

For most builds, do **A first** to test, switch to **B for production launch**.

---

## Step 9: Voice + assistant deploy (Claude does this)

Claude:
- Provisions the bot in Vapi via `vapi/deploy-assistant.sh`
- Uses Cartesia Sonic-2 voice (or your preference)
- Wires the 3 native function tools to your n8n webhooks
- Configures end-of-call webhook
- Assigns your phone number

---

## Step 10: Make a test call

Dial your provisioned number. The bot answers. You speak. It captures lead details, books a slot, sends SMS.

### What to verify:
- [ ] Bot answers within ~1 second
- [ ] Greeting includes bot name + AI disclosure + recording disclosure
- [ ] Bot transcribes your voice correctly (or close)
- [ ] Capturing details works (check `leads` sheet for new row)
- [ ] Booking creates a Google Calendar event with Meet link
- [ ] SMS arrives on your phone
- [ ] Call ends cleanly when you say "thanks, bye"

### Common first-call issues:
- **Bot doesn't respond after greeting**: check that prompt size is under ~6k chars, model is `gpt-4o` not `gpt-4.1`, and tools array doesn't include MCP
- **Tools fail with "no result returned"**: verify n8n response format wraps result in `{"results": [{"toolCallId", "result"}]}`
- **Voice sounds bad**: try Cartesia voice IDs from `CUSTOMIZATION.md`

---

## Step 11: Iterate the prompt

After your first 5–10 test calls, refine `prompts/<bot>-system-prompt-v1.md` based on what felt off. Common things to tune:

- Greeting wording
- How aggressively the bot pivots to booking
- How it handles objections
- Filler phrases before tool calls
- "Always start with acknowledgment word" rule (eliminates dead air)

Re-deploy: `./vapi/deploy-assistant.sh --update`

---

## Step 12: Launch (when bot quality is good)

- Buy a domain (your business name)
- Build a landing page (use Lovable, v0, Claude Design, or hand-code)
- Run Meta click-to-call ads pointed at your AU number
- Watch the leads roll into your Google Sheet
- Close demos via the meetings booked into your calendar

---

## Cost summary

Operating costs once live:

| Item | Cost |
|---|---|
| n8n Cloud Starter | €24/mo (~$40 AUD) |
| Vapi platform fee | $0.05/min |
| GPT-4o-mini (LLM) | ~$0.002/min |
| Deepgram nova-2 (STT) | $0.01/min |
| Cartesia Sonic-2 (TTS) | $0.04/min |
| Vapi telephony (US) | $0.01/min |
| Twilio AU number | $3 USD/mo + $0.013/min |
| MobileMessage SMS | $0.02/SMS |

Per 4-min call: ~$0.50 AUD. At 100 calls/mo: ~$50 AUD voice cost + $40 fixed = ~$90 AUD/mo to run the whole stack.

If you charge clients $699/mo: **~93% margin per client**.

---

## What's NOT included in this template

- Reschedule/cancel flows (deferred — your callers have to email you)
- Multi-tenant routing (one assistant per business; if you sell this as a service to multiple clients, you'll build that layer)
- Customer-facing dashboard (the Google Sheet IS the dashboard for v1)
- Outbound calling
- Multi-language

If you need any of these, they're real engineering projects on top of this template. See `docs/superpowers/specs/` for the original spec.

---

## Getting unstuck

When Claude Code is in the seat, ask it. It has access to:
- The original spec (`docs/superpowers/specs/2026-04-24-callcover-ai-receptionist-design.md`)
- The original implementation plan (`docs/superpowers/plans/2026-04-24-callcover-implementation.md`)
- The build script (`n8n-workflows/build.py`)
- Test scripts (`tests/`)
- Vapi deploy script (`vapi/deploy-assistant.sh`)

If something's broken, give Claude the error message — it can usually trace through and fix it.

For deep architectural debugging, Claude knows the gotchas list in `CLAUDE.md`.
