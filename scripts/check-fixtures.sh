#!/usr/bin/env bash
# Guard: only allowlisted documentation/test IBANs may appear in test fixtures.
set -euo pipefail

ALLOWLIST='DE02100100100006820101|DE02120300000000202051'
FOUND=$(grep -rhoE 'DE[0-9]{20}' api/tests/fixtures/ | grep -vE "^(${ALLOWLIST})$" || true)

if [ -n "$FOUND" ]; then
  echo "Leaked IBAN(s) found in fixtures (not on allowlist):"
  echo "$FOUND" | sort -u
  exit 1
fi

echo "Fixture IBAN check: OK"
