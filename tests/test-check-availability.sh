#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source .env

: "${N8N_BASE_URL:?N8N_BASE_URL required}"

WEBHOOK_URL="${N8N_BASE_URL}/webhook/check-availability"

# Use tomorrow as from_date (cross-platform date)
if date -v+1d +%Y-%m-%d >/dev/null 2>&1; then
  FROM=$(date -v+1d +%Y-%m-%d)  # macOS
else
  FROM=$(date -d "+1 day" +%Y-%m-%d)  # Linux
fi

echo "POSTing to: $WEBHOOK_URL with from_date=$FROM"
curl -sS -X POST "$WEBHOOK_URL" \
  -H "Content-Type: application/json" \
  -d "{\"from_date\": \"$FROM\", \"days_ahead\": 14}" | jq .
echo ""
echo "Expected: { slots: [{iso, human}, ...] } with up to 5 entries."
