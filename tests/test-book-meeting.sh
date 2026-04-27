#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source .env

: "${N8N_BASE_URL:?N8N_BASE_URL required}"
: "${VYAS_MOBILE:?VYAS_MOBILE required (E.164 format, e.g. +61412345678)}"

WEBHOOK_URL="${N8N_BASE_URL}/webhook/book-meeting"

# Use tomorrow at 04:00 UTC (= 14:00 AEST/Sydney)
if date -v+1d -u +"%Y-%m-%dT04:00:00Z" >/dev/null 2>&1; then
  SLOT_ISO=$(date -v+1d -u +"%Y-%m-%dT04:00:00Z")  # macOS
else
  SLOT_ISO=$(date -d "+1 day" -u +"%Y-%m-%dT04:00:00Z")  # Linux
fi

# Pre-condition: a LEAD-001 row should exist. Run test-log-lead.sh first if not.
LEAD_ID="${1:-LEAD-001}"

echo "POSTing to: $WEBHOOK_URL"
echo "  lead_id=$LEAD_ID slot_iso=$SLOT_ISO"
curl -sS -X POST "$WEBHOOK_URL" \
  -H "Content-Type: application/json" \
  -d "$(cat <<EOF
{
  "lead_id": "$LEAD_ID",
  "slot_iso": "$SLOT_ISO",
  "caller_phone": "$VYAS_MOBILE",
  "name": "Test Tradie",
  "business_name": "Test Plumbing Co",
  "trade": "plumber",
  "suburb": "Newtown"
}
EOF
)" | jq .
echo ""
echo "Expected: { success: true, calendar_event_id: \"...\" }"
echo "Verify: calendar event tomorrow 14:00 AEST, two SMS to your phone, leads sheet updated."
