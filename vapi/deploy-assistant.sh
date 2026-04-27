#!/usr/bin/env bash
# Deploys the Maya assistant to Vapi via REST API.
# Prereqs: .env populated with VAPI_API_KEY, N8N_MCP_PRODUCTION_URL, N8N_API_KEY,
#          VAPI_KB_FILE_ID, VAPI_VOICE_ID (ElevenLabs voice).
# Usage: ./vapi/deploy-assistant.sh [--update]
#   No flag → CREATE a new assistant (returns assistant ID)
#   --update → PATCH the existing assistant referenced by VAPI_ASSISTANT_ID

set -euo pipefail

cd "$(dirname "$0")/.."
[ -f .env ] || { echo "ERROR: .env missing. Copy from .env.example."; exit 1; }
source .env

: "${VAPI_API_KEY:?VAPI_API_KEY missing in .env}"
: "${N8N_MCP_PRODUCTION_URL:?N8N_MCP_PRODUCTION_URL missing}"
: "${N8N_API_KEY:?N8N_API_KEY missing}"
: "${VAPI_KB_FILE_ID:?VAPI_KB_FILE_ID missing}"
: "${VAPI_VOICE_ID:?VAPI_VOICE_ID missing}"
: "${N8N_BASE_URL:?N8N_BASE_URL missing}"

WEBHOOK_URL="${N8N_BASE_URL}/webhook/end-of-call-report"

# Substitute placeholders into the deploy config
N8N_BASE="${N8N_BASE_URL%/}"

jq --arg prompt "$(cat prompts/maya-system-prompt-v1.md)" \
   --arg log_lead "$N8N_BASE/webhook/log-lead" \
   --arg check_avail "$N8N_BASE/webhook/check-availability" \
   --arg book "$N8N_BASE/webhook/book-meeting" \
   --arg voice "$VAPI_VOICE_ID" \
   --arg webhook "$WEBHOOK_URL" \
   --arg mobile "$VYAS_MOBILE" \
   '.model.messages[0].content = $prompt
   | (.model.tools[] | select(.function.name == "log_lead") | .server.url) = $log_lead
   | (.model.tools[] | select(.function.name == "check_availability") | .server.url) = $check_avail
   | (.model.tools[] | select(.function.name == "book_meeting") | .server.url) = $book
   | (.model.tools[] | select(.type == "transferCall") | .destinations[0].number) = $mobile
   | del(.model.knowledgeBase)
   | .voice.voiceId = $voice
   | .serverUrl = $webhook' \
   vapi/assistant-config.json > vapi/assistant-config.deploy.json

if [[ "${1:-}" == "--update" ]]; then
  : "${VAPI_ASSISTANT_ID:?VAPI_ASSISTANT_ID required for --update}"
  echo "Updating assistant $VAPI_ASSISTANT_ID..."
  RESPONSE=$(curl -sS -X PATCH "https://api.vapi.ai/assistant/$VAPI_ASSISTANT_ID" \
    -H "Authorization: Bearer $VAPI_API_KEY" \
    -H "Content-Type: application/json" \
    -d @vapi/assistant-config.deploy.json)
  echo "$RESPONSE" | jq '{id, updatedAt, model_first200: .model.messages[0].content[0:200]}'
else
  echo "Creating new assistant..."
  RESPONSE=$(curl -sS -X POST "https://api.vapi.ai/assistant" \
    -H "Authorization: Bearer $VAPI_API_KEY" \
    -H "Content-Type: application/json" \
    -d @vapi/assistant-config.deploy.json)
  ASSISTANT_ID=$(echo "$RESPONSE" | jq -r '.id // empty')
  if [ -z "$ASSISTANT_ID" ]; then
    echo "ERROR: Could not create assistant. Response:"
    echo "$RESPONSE" | jq .
    exit 1
  fi
  echo "✅ Assistant created: $ASSISTANT_ID"
  echo ""
  echo "Add to .env:"
  echo "VAPI_ASSISTANT_ID=$ASSISTANT_ID"
fi

# Clean up secret-laden file
rm -f vapi/assistant-config.deploy.json
