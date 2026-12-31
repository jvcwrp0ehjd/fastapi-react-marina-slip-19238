#!/usr/bin/env bash
# Regenerate every audit artifact from real executions in this sandbox.
# Docker is not required: the verifier runs offline against SQLite and
# the memory cache, plus the real FastAPI app through TestClient when
# the pinned dependencies are installed. The Dockerfile and
# docker-compose.yml provide the containerized api, PostgreSQL, Redis
# and verify stack for live cross container checks.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PYTHON="${PYTHON:-python3}"
mkdir -p audit
export PYTHONDONTWRITEBYTECODE=1
export MARINA_DB="$(mktemp -u).db"
unset DATABASE_URL
unset REDIS_URL

header() {
  echo "command: $1"
  echo "date_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "python: $($PYTHON --version 2>&1)"
  echo "node: $(node --version 2>/dev/null || echo unavailable)"
  if command -v docker >/dev/null 2>&1; then
    echo "docker: $(docker --version)"
  else
    echo "docker: host live proof in audit/live_compose_proof.txt; this audit run is the offline deterministic suite"
  fi
  echo "database_mode: sqlite offline deterministic, seed=519238"
  echo "---"
}

frontend_build() {
  # $1 = patch file, $2 = label
  if [ "${AUDIT_SKIP_FRONTEND_BUILD:-0}" != "1" ] && command -v npm >/dev/null 2>&1; then
    echo "--- frontend production build ($2 tree, temp copy)"
    BUILD_WORK="$(mktemp -d)"
    cp -r workspace "$BUILD_WORK/workspace"
    (cd "$BUILD_WORK" && patch -p1 --quiet < "$ROOT/$1")
    (cd "$BUILD_WORK/workspace/frontend" && npm ci --no-audit --no-fund >"$BUILD_WORK/npm-ci.log" 2>&1 && tail -n 2 "$BUILD_WORK/npm-ci.log" && npm run build 2>&1)
    echo "frontend_build_exit=$?"
    rm -rf "$BUILD_WORK"
  else
    echo "frontend build skipped by AUDIT_SKIP_FRONTEND_BUILD or npm unavailable"
  fi
}

{
  header "PYTHON=$PYTHON bash verifier/run_verifier.sh nop"
  PYTHON="$PYTHON" bash verifier/run_verifier.sh nop 2>&1
  echo "exit_code=$?"
  echo "expected: verifier FAILS on the unimplemented baseline"
} > audit/nop_result.txt

{
  header "PYTHON=$PYTHON bash verifier/run_verifier.sh reference"
  echo "seed determinism check (two fresh databases, seed=519238):"
  "$PYTHON" -B - <<'PYEOF'
import hashlib, os, sqlite3, sys, tempfile
sys.path.insert(0, os.getcwd())
from workspace.backend.store import init_db
hashes = []
for _ in range(2):
    path = tempfile.mktemp(suffix=".db")
    print(init_db(path))
    conn = sqlite3.connect(path)
    dump = "\n".join(conn.iterdump())
    hashes.append(hashlib.sha256(dump.encode()).hexdigest())
    conn.close()
    os.unlink(path)
print("seed_dump_sha256:", hashes)
print("identical:", hashes[0] == hashes[1])
PYEOF
  echo "---"
  PYTHON="$PYTHON" bash verifier/run_verifier.sh reference 2>&1
  echo "exit_code=$?"
  frontend_build solution/reference.patch reference
} > audit/oracle_result.txt

{
  header "PYTHON=$PYTHON bash verifier/run_verifier.sh alt"
  PYTHON="$PYTHON" bash verifier/run_verifier.sh alt 2>&1
  echo "exit_code=$?"
  frontend_build solution/alt_impl.patch alt
} > audit/alt_impl_result.txt

{
  header "PYTHON=$PYTHON $PYTHON verifier/negative_controls.py"
  PYTHON="$PYTHON" "$PYTHON" -B verifier/negative_controls.py 2>&1
  echo "exit_code=$?"
} > audit/negative_controls.txt

{
  header "$PYTHON -B verifier/compliance_scan.py"
  "$PYTHON" -B verifier/compliance_scan.py 2>&1
  echo "exit_code=$?"
} > audit/compliance_scan.txt

{
  header "$PYTHON -B verifier/package_stats.py"
  "$PYTHON" -B verifier/package_stats.py 2>&1
  echo "exit_code=$?"
} > audit/package_stats.txt

find . -type f \
  -not -path "./.git/*" \
  -not -path "*/node_modules/*" \
  -not -path "*/dist/*" \
  -not -path "*/__pycache__/*" \
  -not -name "*.db" -not -name "*.db-wal" -not -name "*.db-shm" \
  -not -name "*.pyc" \
  -not -path "./audit/SHA256SUMS" \
  | LC_ALL=C sort \
  | sed 's|^\./||' \
  | xargs sha256sum > audit/SHA256SUMS

echo "audit artifacts written"
SHA_OUT="$(mktemp)"
sha256sum -c audit/SHA256SUMS >"$SHA_OUT" 2>&1
SHA_STATUS=$?
tail -n 3 "$SHA_OUT"
rm -f "$SHA_OUT"
echo "sha256sum_check_exit=$SHA_STATUS"
grep -E "Ran [0-9]+ tests|VERIFIER|exit_code|UI logic" audit/nop_result.txt audit/oracle_result.txt audit/alt_impl_result.txt
grep -E "negative control|rejected:" audit/negative_controls.txt
cat audit/compliance_scan.txt
cat audit/package_stats.txt
