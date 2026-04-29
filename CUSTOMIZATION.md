# Customization Guide

This template was originally built for CallCover (AI receptionist for AU plumbers). To adapt it to a different business, swap the following.

Claude Code will do most of this automatically when you answer the discovery questions in `CLAUDE.md`. This doc is the **reference** if you want to edit by hand or understand what's changing.

---

## 1. Business identity

### `prompts/<bot>-system-prompt-v1.md`

Replace the opening identity paragraph:

```
[Original]
You are Maya, the AI receptionist for CallCover. CallCover sells AI voice
receptionists to Australian tradies (plumbers, electricians, HVAC). The caller
saw a Facebook ad and called this number.

[Your version]
You are <bot_name>, the AI receptionist for <business_name>. <business_name>
<does what>. The caller <typical caller context>.
```

Then customize:
- The `THE CALL IS THE LIVE DEMO` paragraph — keep if your business is itself a voice/AI product, otherwise rewrite to describe what the bot is for
- The `# OPENING` section — your bot's first sentence
- The `# CALLCOVER FACTS` section — rename to your business name + rewrite all subsections (pricing, ROI math, services, objections)

### `kb/<bot>-kb-v1.md`

If you're using a separate KB PDF (we recommend inlining KB into the prompt for KBs <2KB), rewrite all sections to match your business.

If using inline KB (recommended), this file is just for documentation/reference.

### Vapi assistant `firstMessage`

In `vapi/assistant-config.json`:
```json
"firstMessage": "Hi there! This is <bot_name>, your AI receptionist at <business_name>. Just a heads up, this call is recorded. So, what brings you in today?"
```

### Voicemail message (rare but matters if Vapi calls outbound)
```json
"voicemailMessage": "Hi, this is <bot_name> from <business_name>. ..."
```

---

## 2. Voice + accent

In `.env`:
```
VAPI_VOICE_ID=<UUID>
```

Picking a voice:
- **Australian female**: `043cfc81-d69f-4bee-ae1e-7862cb358650` (Cartesia "Australian Woman")
- **Australian female (formal)**: `8985388c-1332-4ce7-8d55-789628aa3df4` (Cartesia "Australian Narrator Lady")
- **British female**: `79a125e8-cd45-4c13-8a67-188112f4dd22` (Cartesia "British Lady")
- **Other**: browse Vapi dashboard → Voice section → Cartesia tab

For non-AU markets, you'll likely want a different voice + the transcriber language code.

In `vapi/assistant-config.json`:
```json
"transcriber": {
  "model": "nova-2",
  "language": "en-AU",  // change to en-US, en-GB, etc.
  "provider": "deepgram",
  "endpointing": 300
}
```

---

## 3. Calendar hours

The `check_availability` workflow currently allows Mon–Fri 9am–5pm AEST.

In `n8n-workflows/build.py`, find `workflow_check_availability` and look for the slot generation Code node:

```javascript
// Currently:
if (dow === 0 || dow === 6) continue;  // skip weekends
for (let hour = 9; hour < 17; hour++) {
  // 9am to 5pm
```

Change `dow` checks to allow other days, change `hour` range to extend hours, change the timezone offset (`hour - 10` is for AEST/UTC+10) for other regions.

Then redeploy:
```bash
python3 n8n-workflows/build.py check_availability
```

---

## 4. Tools

Currently 5 tools:
1. `log_lead` — capture caller details
2. `check_availability` — find open slots
3. `book_meeting` — book the meeting
4. `transfer_to_vyas` — Vapi-native warm transfer
5. `endCall` — Vapi-native

To add a new tool (e.g., `get_quote` for a quoting business):

1. Add a builder function in `n8n-workflows/build.py` (copy `workflow_log_lead` as a template)
2. Add the tool definition to `vapi/assistant-config.json` `tools` array (copy the `log_lead` tool entry as a template)
3. Update the system prompt to instruct the bot when to use it
4. Redeploy both: `python3 n8n-workflows/build.py get_quote && ./vapi/deploy-assistant.sh --update`

---

## 5. SMS provider

Currently uses **MobileMessage** (AU). To swap:

### Twilio (global):
- n8n Twilio credential (native node)
- In `book_meeting` workflow, replace HTTP Request node with Twilio "Send SMS" node
- Need a Twilio number with SMS capability

### Other providers:
- Use n8n's HTTP Request node + Basic Auth or Bearer Token credential
- Update the URL + body format in `book_meeting` and `reminder_sms` workflows

---

## 6. Phone number provider

Vapi supports:
- Vapi-native (US/Canada only, instant)
- Twilio (global, regulatory bundles for some countries)
- Telnyx (cheaper, similar regulatory)
- Vonage (rare)
- BYO SIP trunk (advanced)

For non-AU markets, Vapi-native US number is fastest for testing. Production phone numbers always BYO via the user's preferred carrier.

---

## 7. Owner phone for SMS notifications

The `book_meeting` workflow sends an SMS notification to the owner when a booking happens. Currently uses `VYAS_MOBILE` env var.

In `.env`:
```
VYAS_MOBILE=+61412345678
```

If you want to rename for clarity:
```
OWNER_MOBILE=+61412345678
```

Then update the n8n workflow's HTTP Request node where it references the env var.

---

## 8. Pricing in the KB

The KB section "Pricing" currently says $300/week. Edit `prompts/<bot>-system-prompt-v1.md` `## Pricing` section to your real pricing structure. Be specific — the bot quotes only what's in the KB.

---

## 9. Industry-specific qualifying questions

The current prompt asks 3 questions for qualifying tradies:
- Calls per day
- Missed calls
- After-hours handling

For other industries:
- **Lawyers:** "What kind of matter?", "Have you spoken to anyone else?", "Time-sensitive?"
- **Dentists:** "New or existing patient?", "Insurance?", "Type of appointment?"
- **Salons:** "What service?", "Stylist preference?", "Today or another day?"
- **Real estate:** "Buying or selling?", "Pre-approved?", "Timeline?"

Replace the qualifying section in the prompt accordingly.

---

## 10. Objection bank

Replace `## Common objections — handle directly` in the prompt. Tradie objections (price, robotic, mistakes) won't apply to other industries. Common universal objections:

- "Are you actually AI?" — disclose
- "How does my data stay safe?" — privacy answer
- "Can I cancel?" — terms

Industry-specific:
- **Lawyers:** "Will my information stay confidential?", "Is this advice?"
- **Healthcare:** "Is this HIPAA compliant?" (DON'T claim HIPAA without going through Vapi's compliance — costs $1k/mo)
- **Sales bots:** "What's the catch?", "How is this different from <competitor>?"

---

## 11. Booking destination

Currently `book_meeting` creates a Google Calendar event with Google Meet link.

Alternatives:
- **Calendly link** — bot SMSes the caller a Calendly link instead of booking directly. Simpler. Less polished.
- **Zoom integration** — replace Google Meet conferencing in the workflow with Zoom node
- **Phone callback** — bot just captures preferred callback time, owner calls them
- **In-person at business location** — calendar event without conferencing

Edit the `book_meeting` workflow's "Create calendar event" node accordingly.

---

## 12. Lead destination beyond Google Sheets

The Google Sheet is the v1 CRM. To expand:
- **HubSpot:** add an HTTP Request node to `log_lead` that POSTs to HubSpot's contacts API
- **Pipedrive:** same pattern, different endpoint
- **Postgres / Supabase:** add a database node
- **Custom app:** HTTP POST to your API

Add the new destination IN ADDITION to the Sheet write — never replace until you trust the new system.

---

## 13. Compliance notes

**Australia (current default):** Privacy Act 1988 — note that recordings are processed in US (Vapi/Google). For enterprise clients, this becomes a sales objection — be ready with an answer.

**EU (GDPR):** This template is NOT GDPR-compliant out of the box. You need:
- Data Processing Agreement with Vapi
- Right to deletion workflow
- Cookie consent on website
- Different SMS provider (MobileMessage is AU-only)

**US (state-by-state):** Two-party consent states (CA, FL, IL, etc.) — bot already discloses recording in the greeting, which satisfies most.

**HIPAA (US healthcare):** Vapi has HIPAA mode but costs +$1,000/mo. Don't go this direction without a compliance lawyer.

---

## 14. The fastest customisation path

If you just want to clone CallCover for a similar business:

1. Find/replace `CallCover` → `<your business>` across `prompts/`, `kb/`, `vapi/assistant-config.json`
2. Find/replace `Maya` → `<bot name>`
3. Find/replace `tradies` and trade-specific terms in the prompt with your industry
4. Update pricing in the KB
5. Re-record/regenerate the KB PDF if used
6. Redeploy: `./vapi/deploy-assistant.sh --update`
7. Test call

That's about 30 minutes of manual editing if Claude doesn't drive it.

---

## What NOT to change

These are baked-in for hard-learned reasons (see `CLAUDE.md` "Architecture decisions"):

- Don't switch back to MCP tools — token explosion
- Don't switch back to Vapi `canonical` KB provider — bloat
- Don't try `gpt-4.1` — Azure validation issues
- Don't set `endpointing` > 500ms — Vapi rejects
- Don't return raw JSON from custom tool webhooks — must be `{"results": [{"toolCallId", "result"}]}`
- Don't skip the apostrophe prefix on phone numbers stored in Sheets
- Don't expect Cartesia voice IDs to be discoverable via Vapi UI alone — use the SignalWire reference table for verified UUIDs
