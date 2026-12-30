#!/bin/sh
# Overlap protection, availability and atomic debit.
set -u
export PYTHONDONTWRITEBYTECODE=1
unset DATABASE_URL
unset REDIS_URL
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
OUT="$(mktemp)"
export MARINA_DB="$OUT.db"
trap 'rm -f "$OUT" "$OUT.db" "$OUT.db-wal" "$OUT.db-shm"' EXIT
MARINA_ROOT="$ROOT" PYTHONPATH="$ROOT/verifier" python3 -B -m unittest -v test_marina_behavior.MarinaBehaviorTest.test_overlap_rejected_409 test_marina_behavior.MarinaBehaviorTest.test_adjacent_half_open_allowed test_marina_behavior.MarinaBehaviorTest.test_availability_reflects_booking test_marina_behavior.MarinaBehaviorTest.test_insufficient_credit_402_no_side_effects test_marina_behavior.MarinaBehaviorTest.test_concurrent_debits_never_overdraw >"$OUT" 2>&1
STATUS=$?
tail -n 20 "$OUT"
if [ "$STATUS" -ne 0 ]; then
  echo "CHECKPOINT m3 FAIL"
  exit 1
fi
echo "CHECKPOINT m3 PASS"
