#!/bin/sh
# Vessel fit gating and seasonal pricing.
set -u
export PYTHONDONTWRITEBYTECODE=1
unset DATABASE_URL
unset REDIS_URL
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
OUT="$(mktemp)"
export MARINA_DB="$OUT.db"
trap 'rm -f "$OUT" "$OUT.db" "$OUT.db-wal" "$OUT.db-shm"' EXIT
MARINA_ROOT="$ROOT" PYTHONPATH="$ROOT/verifier" python3 -B -m unittest -v test_marina_behavior.MarinaBehaviorTest.test_fit_length_rejected_422 test_marina_behavior.MarinaBehaviorTest.test_fit_beam_and_draft_rejected_422 test_marina_behavior.MarinaBehaviorTest.test_fit_power_exceeds_slip_422 test_marina_behavior.MarinaBehaviorTest.test_exact_fit_boundary_allowed test_marina_behavior.MarinaBehaviorTest.test_invalid_range_and_power_422 test_marina_behavior.MarinaBehaviorTest.test_unknown_owner_and_slip_404 test_marina_behavior.MarinaBehaviorTest.test_peak_pricing_exact test_marina_behavior.MarinaBehaviorTest.test_cross_season_pricing_exact test_marina_behavior.MarinaBehaviorTest.test_off_season_no_power_pricing >"$OUT" 2>&1
STATUS=$?
tail -n 20 "$OUT"
if [ "$STATUS" -ne 0 ]; then
  echo "CHECKPOINT m2 FAIL"
  exit 1
fi
echo "CHECKPOINT m2 PASS"
