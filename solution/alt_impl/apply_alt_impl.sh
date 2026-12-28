#!/usr/bin/env bash
# Apply the alternative implementation to the baseline workspace.
# The alternative uses optimistic compare and swap debits, an
# INSERT ... SELECT overlap guard and table driven integer cent pricing.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
patch -p1 < solution/alt_impl/alt_impl.patch
echo "alternative implementation applied"
