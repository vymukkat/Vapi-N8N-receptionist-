#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source .env

: "${N8N_BASE_URL:?N8N_BASE_URL required}"

WEBHOOK_URL="${N8N_BASE_URL}/webhook/log-lead"

echo "POSTing to: $WEBHOOK_URL"
curl -sS -X POST "$WEBHOOK_URL" \
  -H "Content-Type: application/json" \
  -d '{
    "caller_phone": "+61412345678",
    "name": "Test Tradie",
    "business_name": "Test Plumbing Co",
    "trade": "plumber",
    "suburb": "Newtown"
  }' | jq .
echo ""
echo "Expected: { success: true, lead_id: \"LEAD-XXX\" }"
echo "Check the leads sheet for a new row."
