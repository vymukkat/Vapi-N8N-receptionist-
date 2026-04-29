# AI Voice Receptionist Template — Claude Code Instructions

You are helping a user build an AI voice receptionist for their business, using the same architecture as CallCover (the original build this template is derived from).

## What this project is

A production-ready template for building an AI voice receptionist that:

- Answers inbound calls via **Vapi** (front-end)
- Backs onto **n8n** workflows (lead capture, calendar booking, SMS notifications)
- Uses **Google Calendar + Google Sheets** for scheduling and lead storage
- Sends SMS via **MobileMessage** (AU SMS provider) or substitutable provider
- Costs ~$0.51 AUD per 4-min call when self-running

## YOUR JOB AS CLAUDE CODE

When the user opens this repo in a fresh session, you should:

1. **Welcome them** — explain what they're about to build (one paragraph)
2. **Establish the use case** — ask about their business (industry, what the bot is for, target callers, etc.) — see "Discovery Questions" below
3. **Walk them through credentials** — point them at signup pages, save credentials to `.env` as they paste them
4. **Customize the templates** — generate a system prompt + KB tuned to THEIR business, NOT CallCover's
5. **Build the n8n workflows** — run `n8n-workflows/build.py` to deploy via API
6. **Deploy the Vapi assistant** — run `vapi/deploy-assistant.sh`
7. **Test end-to-end** — guide them through their first test call

You are not deploying to CallCover. You are building for whatever business the user describes.

## Discovery Questions (ask one at a time, conversationally)

1. What's the name of your business?
2. What's the bot's name? (suggest something based on their brand if they want)
3. What does your business do? (industry, products/services)
4. Who is the typical caller? (existing customers? leads from ads? both?)
5. What's the goal of the call?
   - Capture lead + book a demo (sales bot — like CallCover)
   - Take customer service inquiries (intake bot)
   - Handle bookings (e.g., hair salon, plumber, dentist)
   - Other
6. What information must the bot capture? (name, phone, address, problem, etc.)
7. What outcome should the bot drive to? (book a calendar slot? SMS owner? log lead?)
8. What's the price/value proposition the bot should communicate?
9. Any objections it'll commonly hear that need pre-baked answers?
10. Australian business? International? (affects telephony / SMS provider choice)

DON'T dump these on them in one message. Conversational, one at a time.

## Files in this repo

| File | Purpose |
|---|---|
| `CLAUDE.md` | This file (your instructions) |
| `README.md` | Human-facing intro + quick start |
| `SETUP-GUIDE.md` | Detailed step-by-step walkthrough for the human |
| `CUSTOMIZATION.md` | What to swap per-business |
| `.env.example` | Credentials template |
| `prompts/maya-system-prompt-v1.md` | The system prompt template (CallCover example — REWRITE this for the user's business) |
| `kb/callcover-kb-v1.md` | KB content template (rewrite per business) |
| `kb/callcover-kb-v1.pdf` | Generated PDF (regenerate after rewriting markdown) |
| `n8n-workflows/build.py` | Builds + deploys all 5 workflows via n8n API |
| `n8n-workflows/01-log-lead.json` etc. | Exported workflow JSONs (reference only) |
| `vapi/assistant-config.json` | Vapi assistant config template (substituted by deploy script) |
| `vapi/deploy-assistant.sh` | Deploys the assistant via Vapi API |
| `tests/test-*.sh` | Curl scripts to test each n8n webhook |
| `data/callcover-ops-leads.csv` | Example CSV for the leads sheet |
| `data/callcover-ops-call-log.csv` | Example CSV for call_log sheet |
| `docs/superpowers/specs/2026-04-24-callcover-ai-receptionist-design.md` | Original spec (reference) |
| `docs/superpowers/plans/2026-04-24-callcover-implementation.md` | Original implementation plan (reference) |

## Build sequence

Once you have the user's business answers + credentials, the order is:

### 1. Customize content for THEIR business
- Rewrite `prompts/maya-system-prompt-v1.md` with their business identity, FAQ, objection handling, booking flow
- Rewrite `kb/callcover-kb-v1.md` with their pricing, ROI math, services
- Regenerate the KB PDF (instructions in `SETUP-GUIDE.md`)

### 2. User signs up for accounts (point them at the URLs)
- Vapi: https://dashboard.vapi.ai
- n8n Cloud: https://app.n8n.cloud (Starter plan needed for API access)
- Google account (probably have one)
- SMS provider:
  - Australia: MobileMessage at https://mobilemessage.com.au
  - US/Global: Twilio (different setup, see notes)
- Optional later: Stripe for billing, Twilio for AU phone number

### 3. User pastes credentials → you save to .env
Required keys (see `.env.example` for full list):
- `VAPI_API_KEY`
- `N8N_API_KEY`, `N8N_BASE_URL`
- SMS credentials (provider-specific)
- `VYAS_MOBILE` (rename to user's mobile — the variable references owner's phone for SMS notifications)
- Google Sheet ID (after they create the sheet — see step 4)

### 4. Google setup (UI tasks the user must do)
- Create a Google Sheet with two tabs: `leads` and `call_log` — use the CSV templates in `data/`
- In n8n UI: create Google Calendar OAuth credential ("Sign in with Google")
- In n8n UI: create Google Sheets OAuth credential
- Save credential IDs to `.env`:
  - `N8N_CRED_GOOGLE_CALENDAR`
  - `N8N_CRED_GOOGLE_SHEETS`

### 5. Provider credential in n8n (UI or API)
- For MobileMessage: create HTTP Basic Auth credential in n8n. Can be done via API:
  ```bash
  curl -X POST "$N8N_BASE_URL/api/v1/credentials" \
    -H "X-N8N-API-KEY: $N8N_API_KEY" \
    -H "Content-Type: application/json" \
    -d "{\"name\": \"MobileMessage\", \"type\": \"httpBasicAuth\", \"data\": {\"user\": \"$MOBILEMESSAGE_USERNAME\", \"password\": \"$MOBILEMESSAGE_PASSWORD\"}}"
  ```
- Save returned ID to `.env` as `N8N_CRED_MOBILEMESSAGE`

### 6. Build n8n workflows
```bash
python3 n8n-workflows/build.py
```
This deploys: log_lead, check_availability, book_meeting, end_of_call_report, reminder_sms, mcp_server (note: in current architecture we use native function tools NOT MCP — see `vapi/assistant-config.json` for the canonical version). Workflow IDs auto-saved to `.env`.

### 7. Provision a phone number
- Vapi-direct US number for testing: `curl -X POST -H "Authorization: Bearer $VAPI_API_KEY" -d '{"provider": "vapi", "numberDesiredAreaCode": "<area>"}' https://api.vapi.ai/phone-number`
- AU number: BYO via Twilio (regulatory bundle required, 1–3 days approval)
- Save `VAPI_PHONE_NUMBER_ID` to `.env`

### 8. Upload KB PDF to Vapi
```bash
curl -H "Authorization: Bearer $VAPI_API_KEY" \
  -F "file=@kb/<your-kb>.pdf" \
  https://api.vapi.ai/file
```
Save returned file ID to `.env` as `VAPI_KB_FILE_ID` (note: the current production setup has KB inlined into prompt, not used as canonical KB — see notes below).

### 9. Pick voice + deploy assistant
- Pick a voice ID:
  - Cartesia AU female: `043cfc81-d69f-4bee-ae1e-7862cb358650` (Australian Woman)
  - Cartesia AU female: `8985388c-1332-4ce7-8d55-789628aa3df4` (Australian Narrator Lady)
  - Or browse Vapi dashboard → Voice section
- Save to `.env` as `VAPI_VOICE_ID`
- Deploy: `./vapi/deploy-assistant.sh`
- Save returned `VAPI_ASSISTANT_ID` to `.env`

### 10. Assign phone number to assistant
```bash
curl -X PATCH "https://api.vapi.ai/phone-number/$VAPI_PHONE_NUMBER_ID" \
  -H "Authorization: Bearer $VAPI_API_KEY" \
  -H "Content-Type: application/json" \
  -d "{\"assistantId\": \"$VAPI_ASSISTANT_ID\"}"
```

### 11. Make a test call
User dials their Vapi number. Verify:
- Bot answers
- Transcribes their voice (Deepgram nova-2 default)
- Tool calls succeed (check Google Sheet for new lead row, calendar for event, phone for SMS)
- Call ends properly

## Architecture decisions to know

These are NOT defaults — they were learned the hard way during the original build:

### Use native function tools, NOT MCP
Vapi's MCP integration injects tool schemas into every LLM call, ballooning token count by 70k+ tokens (Azure OpenAI rejects with 400). The current canonical config uses 3 native function tools (`log_lead`, `check_availability`, `book_meeting`) pointing at separate n8n webhooks. The MCP server build is in `build.py` for reference but should NOT be deployed.

### Inline KB instead of canonical KB provider
Vapi's `canonical` KB provider similarly bloated prompts to 188k tokens with our PDF. The fix: embed pricing/ROI/objections directly in the system prompt. Only switch to a RAG-based KB (Trieve or custom) once KB exceeds ~3k tokens.

### Vapi response format for custom tools
n8n webhooks must return: `{"results": [{"toolCallId": "<id>", "result": "<string>"}]}` — NOT raw JSON. Otherwise Vapi reports "No result returned." All workflows in `build.py` already handle this; if you add new tools, replicate the pattern.

### Use gpt-4o, not gpt-4.1
Vapi advertises gpt-4.1 but routes to Azure OpenAI which has validation issues with that model name. Use `gpt-4o` (stable) or `gpt-4o-mini` (faster, ~10x cheaper, what we use).

### Endpointing capped at 500ms
Vapi rejects values >500. We use 300ms (sweet spot for most callers).

### Voice quality matters for sales bots
Vapi-bundled voices are flat. For sales/receptionist use: Cartesia Sonic-2 (~$0.04/min, ~90ms TTFB) or ElevenLabs Turbo v2.5 ($0.08/min, premium). Both bundled in Vapi — no separate API key needed.

### Phone number storage in Sheets
Google Sheets coerces `+61412345678` to numeric `61412345678`. The Code nodes prefix the value with `'` (apostrophe) so Sheets stores as text. When reading back, normalise to digits-only for matching.

### Concurrent slot booking guard
Two callers picking the same slot in 5s would both get a calendar event. The `book_meeting` workflow re-checks availability before creating the event; returns `slot_taken` if conflict.

### Reminder SMS at T-2h
Cron workflow `reminder_sms` runs every 15 min, finds events 2h ahead, sends one SMS reminder per booking. Cuts no-show rates 25–40%.

## What changes per business

When customizing for a different business than CallCover:

| Variable | Where to change |
|---|---|
| Business name | Prompt + KB + first message + assistant name |
| Bot name | Prompt + first message + assistant name + voice |
| Industry / target audience | Prompt opening + KB content + qualifying questions |
| Pricing | KB pricing section |
| ROI math | KB ROI section |
| Objections | KB objection bank |
| Booking outcome | Prompt booking section + book_meeting workflow event title |
| Calendar hours | `check_availability` Code node (currently Mon-Fri 9-5 AEST) |
| Tools needed | Add/remove from `vapi/assistant-config.json` and `n8n-workflows/build.py` |
| Voice | `VAPI_VOICE_ID` env + provider |
| SMS provider | n8n credential + workflow's HTTP Request node config |
| Owner phone for notifications | `VYAS_MOBILE` env var (rename to `OWNER_MOBILE` if you want) |

See `CUSTOMIZATION.md` for detailed swap-out instructions.

## What's intentionally OUT of v1 scope

- Reschedule/cancel flows (deferred to v1.1)
- Multi-tenant config (one assistant per business, not multi-client)
- Trade software integrations (ServiceM8, Tradify) — only Google Calendar/Sheets in v1
- Outbound calling
- Multi-language support
- A customer dashboard UI (Sheets is the v1 dashboard)

## How long this takes a first-time builder

- With Claude Code following this guide: 2–3 hours
- Including waiting for AU regulatory bundle (if BYO Twilio): 1–3 business days
- US testing number can be provisioned instantly via Vapi

## Honest gotchas your user will hit

1. **n8n free tier has no API access** — they MUST upgrade to Starter (€24/mo) or self-host
2. **Google OAuth must be done in n8n UI** — cannot be automated
3. **AU regulatory bundle for Twilio takes 1–3 days** — start it early
4. **Cartesia voice IDs aren't public** — direct user to https://signalwire.com/docs/platform/voice/tts/cartesia for verified UUIDs, or Vapi dashboard voice picker
5. **First few test calls will be rough** — system prompt always needs ~2 iterations after hearing real calls

## Don't deviate from this architecture

The original build wrestled with:
- MCP token explosion
- Azure validation errors on certain prompt content
- KB provider bloat
- Wrong-format tool responses
- Voice latency

All of these are SOLVED in the current canonical config. Don't rebuild from scratch — adapt this template.

If the user has a fundamentally different use case (not voice, not Vapi-compatible), surface that early and either pivot to text-only via a different stack OR escalate to the human partner that this template doesn't fit.

## Final notes

- Cost per call (4-min average) at our stack: ~$0.51 AUD
- Margin at $699/mo client subscription: ~93%
- All credentials must be rotated after the build (treat any pasted in chat as compromised)
- Commit `.env.example` (no real secrets), gitignore `.env`
- Spec doc + plan doc in `docs/superpowers/` are reference reading for understanding the design — don't re-derive

Be calm, methodical, and confirm with the user before each major step. This is a multi-hour build with several account signups along the way. Don't rush them.
