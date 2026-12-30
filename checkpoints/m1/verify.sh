#!/bin/sh
# Catalog and health regression plus compliance scan.
set -u
export PYTHONDONTWRITEBYTECODE=1
unset DATABASE_URL
unset REDIS_URL
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
OUT="$(mktemp)"
export MARINA_DB="$OUT.db"
trap 'rm -f "$OUT" "$OUT.db" "$OUT.db-wal" "$OUT.db-shm"' EXIT
python3 -B verifier/compliance_scan.py --out-dir "$(mktemp -d)" >"$OUT" 2>&1 && MARINA_ROOT="$ROOT" PYTHONPATH="$ROOT/verifier" python3 -B -m unittest -v test_marina_behavior.MarinaBehaviorTest.test_health_and_catalog_regression test_marina_behavior.MarinaBehaviorTest.test_seeded_history_counts test_marina_behavior.MarinaBehaviorTest.test_catalog_summary_and_deep_health >>"$OUT" 2>&1
STATUS=$?
tail -n 20 "$OUT"
if [ "$STATUS" -ne 0 ]; then
  echo "CHECKPOINT m1 FAIL"
  exit 1
fi
echo "CHECKPOINT m1 PASS"
