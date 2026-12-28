#!/usr/bin/env bash
# Apply the reference implementation to the baseline workspace.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
patch -p1 < solution/reference.patch
echo "reference solution applied"
