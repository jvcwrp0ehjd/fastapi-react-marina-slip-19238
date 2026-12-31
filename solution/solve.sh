#!/usr/bin/env bash
# Apply a solution implementation to the baseline workspace.
# Applies solution/reference.patch by default; with ALT=1 it
# applies solution/alt_impl.patch instead.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [ "${ALT:-0}" = "1" ]; then
  PATCH="solution/alt_impl.patch"
else
  PATCH="solution/reference.patch"
fi
if git apply --check "$PATCH" 2>/dev/null; then
  git apply "$PATCH"
else
  patch -p1 < "$PATCH"
fi
echo "$PATCH applied"
