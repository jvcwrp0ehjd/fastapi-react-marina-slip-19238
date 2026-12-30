#!/usr/bin/env bash
# Behavior verifier. Usage: bash verifier/run_verifier.sh [reference|alt|nop]
# Copies the baseline workspace to a temp tree, applies the requested
# implementation patch, then runs the API behavior tests and the Node UI
# logic tests against that copy. Exit code is the verifier verdict.
# The offline run is pinned to SQLite and the memory cache so results
# stay deterministic regardless of the surrounding environment.
set -u
MODE="${1:-reference}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
export PYTHONDONTWRITEBYTECODE=1
export MARINA_DB="$WORK/marina.db"
unset DATABASE_URL
unset REDIS_URL

mkdir -p "$WORK/tree"
cp -r "$ROOT/workspace" "$WORK/tree/workspace"

case "$MODE" in
  reference)
    (cd "$WORK/tree" && patch -p1 --quiet < "$ROOT/solution/reference.patch") || exit 2
    ;;
  alt)
    (cd "$WORK/tree" && patch -p1 --quiet < "$ROOT/solution/alt_impl.patch") || exit 2
    ;;
  nop)
    ;;
  *)
    echo "unknown mode: $MODE" >&2
    exit 2
    ;;
esac

echo "verifier mode: $MODE"
"$PYTHON" --version
"$PYTHON" -B -c "import importlib.util; print('fastapi installed:', bool(importlib.util.find_spec('fastapi')))"
node --version

MARINA_ROOT="$WORK/tree" "$PYTHON" -B -m unittest discover \
  -s "$ROOT/verifier" -p "test_marina_behavior.py" -v
API_STATUS=$?

node "$ROOT/verifier/test_ui_logic.mjs" \
  "$WORK/tree/workspace/frontend/src/bookingLogic.js"
UI_STATUS=$?

echo "api_tests_exit=$API_STATUS ui_tests_exit=$UI_STATUS"
if [ "$API_STATUS" -eq 0 ] && [ "$UI_STATUS" -eq 0 ]; then
  echo "VERIFIER PASS mode=$MODE"
  exit 0
fi
echo "VERIFIER FAIL mode=$MODE"
exit 1
