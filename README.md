# AI Voice Receptionist Template

A production-tested template for building an AI voice receptionist using Vapi + n8n + Google Calendar/Sheets. Originally built for CallCover (AU plumbers); generalised so any business can clone and customise.

## What this builds

- **Vapi** assistant that answers calls (premium voice, ~1s response time)
- **n8n** backend with 5 workflows (lead capture, calendar booking, SMS, reminders, post-call logging)
- **Google Sheet** as your lead database
- **Google Calendar** for meeting bookings
- **MobileMessage** (or any SMS provider) for confirmation texts
- ~93% gross margin per call at $699/mo client pricing

## Quick start

1. **Open this repo in Claude Code:**
   ```bash
   git clone <repo-url> my-receptionist
   cd my-receptionist
   claude
   ```
2. **Claude reads `CLAUDE.md` automatically** and starts walking you through:
   - Discovery questions about your business
   - Account signups (Vapi, n8n, Google, SMS provider)
   - Customising the prompt + KB for YOUR business
   - Building the n8n workflows via API
   - Deploying the Vapi assistant
   - Testing your first call

3. **Total time:** 2–4 hours of your time. Most automation handled by Claude.

## What's in this repo

| File / Folder | Purpose |
|---|---|
| `CLAUDE.md` | Instructions for Claude Code — read by Claude when you open the repo |
| `SETUP-GUIDE.md` | Detailed step-by-step walkthrough for humans |
| `CUSTOMIZATION.md` | What to swap when adapting to a new business |
| `.env.example` | Credentials template |
| `prompts/` | System prompt for the bot (rewrite per business) |
| `kb/` | Knowledge base content (rewrite per business) |
| `n8n-workflows/build.py` | Builds & deploys all n8n workflows via API |
| `n8n-workflows/*.json` | Exported workflow definitions (reference) |
| `vapi/assistant-config.json` | Vapi assistant config template |
| `vapi/deploy-assistant.sh` | Deploys the assistant via Vapi API |
| `tests/test-*.sh` | Curl scripts to verify each n8n webhook works |
| `data/*.csv` | Templates for Google Sheet headers |
| `docs/superpowers/specs/` | Original spec doc (architectural reference) |
| `docs/superpowers/plans/` | Original implementation plan |

## What you'll need

Before starting:
- Email for account signups
- Mobile phone (to receive test SMS)
- Google account (for Calendar + Sheets)
- Credit card (n8n Starter ~$40/mo, Vapi pay-as-you-go from $5)
- ABN (free, optional, takes 15 min at abr.gov.au)
- Photo ID (only if you want an Australian phone number)

## Architecture lessons learned

This template incorporates fixes for several gotchas that aren't documented anywhere:

1. **Use native function tools, not MCP** — MCP injects 70k+ extra tokens per call
2. **Inline KB into the system prompt** — Vapi's `canonical` KB provider bloats prompts to 188k tokens
3. **Use gpt-4o or gpt-4o-mini, not gpt-4.1** — Azure routing validation issues
4. **Wrap n8n tool responses** in `{"results": [{"toolCallId", "result"}]}` format
5. **Endpointing capped at 500ms** in Vapi
6. **Store phone numbers as text** in Sheets (apostrophe prefix) to avoid numeric coercion

See `CLAUDE.md` "Architecture decisions" for the full list.

## Costs

| Item | Per call (4-min) | Monthly fixed |
|---|---|---|
| Vapi platform | $0.20 USD | — |
| GPT-4o-mini | $0.002 USD | — |
| Cartesia Sonic-2 (TTS) | $0.16 USD | — |
| Deepgram nova-2 (STT) | $0.04 USD | — |
| Vapi telephony (US) | $0.04 USD | — |
| MobileMessage SMS (×2) | $0.02 USD | — |
| **Per-call total** | **~$0.49 USD** (~$0.76 AUD) | — |
| n8n Cloud Starter | — | €24 |
| Phone number (US Vapi or AU Twilio) | — | $2–3 USD |

At 100 calls/mo: ~$130 AUD all-in.

## Out of scope (v1)

- Reschedule / cancel flows
- Multi-tenant routing
- Customer-facing dashboard (Sheet IS the dashboard)
- Outbound calling
- Multi-language

If you need any of those, they're real engineering projects on top of this template.

## License / Attribution

Built by Vyas (CallCover, AU). Ship it, learn from it, branch it. The hard-won lessons in `CLAUDE.md` are the real value.

---

## For your friend (or future you)

Just open this repo in Claude Code and let it read `CLAUDE.md`. It'll do the rest.
