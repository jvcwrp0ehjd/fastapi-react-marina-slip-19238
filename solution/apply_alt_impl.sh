#!/usr/bin/env bash
# Apply the alternative implementation to the baseline workspace.
# The alternative uses a month indexed integer cent rate table,
# optimistic compare and swap debits, an insert select overlap guard
# and SQL aggregated statements, with a differently structured UI.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
patch -p1 < solution/alt_impl.patch
echo "alternative implementation applied"
