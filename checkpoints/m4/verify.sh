#!/bin/sh
# Cancellation ledger, statements, transports and UI logic.
set -u
export PYTHONDONTWRITEBYTECODE=1
unset DATABASE_URL
unset REDIS_URL
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
OUT="$(mktemp)"
export MARINA_DB="$OUT.db"
trap 'rm -f "$OUT" "$OUT.db" "$OUT.db-wal" "$OUT.db-shm"' EXIT
MARINA_ROOT="$ROOT" PYTHONPATH="$ROOT/verifier" python3 -B -m unittest -v test_marina_behavior.MarinaBehaviorTest.test_early_cancel_full_refund test_marina_behavior.MarinaBehaviorTest.test_late_cancel_fee_ledger test_marina_behavior.MarinaBehaviorTest.test_double_cancel_409_and_rebook_after_cancel test_marina_behavior.MarinaBehaviorTest.test_statement_sums_match_ledger test_marina_behavior.MarinaBehaviorTest.test_get_reservation_roundtrip test_marina_behavior.MarinaBehaviorTest.test_fallback_asgi_transport >"$OUT" 2>&1 && node verifier/test_ui_logic.mjs workspace/frontend/src/bookingLogic.js >>"$OUT" 2>&1
STATUS=$?
tail -n 20 "$OUT"
if [ "$STATUS" -ne 0 ]; then
  echo "CHECKPOINT m4 FAIL"
  exit 1
fi
echo "CHECKPOINT m4 PASS"
