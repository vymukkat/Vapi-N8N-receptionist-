#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source .env

: "${N8N_BASE_URL:?N8N_BASE_URL required}"

WEBHOOK_URL="${N8N_BASE_URL}/webhook/end-of-call-report"

echo "POSTing to: $WEBHOOK_URL"
curl -sS -X POST "$WEBHOOK_URL" \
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
echo ""
echo "Expected: { received: true } and a new row in call_log sheet."
