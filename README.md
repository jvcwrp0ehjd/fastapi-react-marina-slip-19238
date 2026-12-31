# FastAPI and React marina slip reservations

A complete B5 full stack feature development task package. A community
marina needs wet slip and shore power reservations with vessel fit
gating, overlap protection, seasonal pricing, atomic harbor credit
debits, late cancel fees and monthly statements, in FastAPI plus
React 18 with PostgreSQL 16 and Redis 7.2 in Compose and a
deterministic SQLite mode for offline verification.

Start with `instruction.md`. The baseline lives in `workspace/`, the
reference solution in `solution/`, a second structurally different
implementation at `solution/alt_impl.patch`, the behavior verifier
in `verifier/`, milestone checkpoints in `checkpoints/`, and real
executed evidence in `audit/`.

Quick checks, offline with Python 3.12 and Node:

```bash
bash verifier/run_verifier.sh reference
bash verifier/run_verifier.sh alt
bash verifier/run_verifier.sh nop
python3 -B verifier/negative_controls.py
python3 -B verifier/compliance_scan.py
python3 -B verifier/package_stats.py
sha256sum -c audit/SHA256SUMS
```

Container run:

```bash
docker compose up --build
docker compose --profile verify run --rm verify
```

Then open http://localhost:8000 for the slip map UI. The verify run
checks the api, PostgreSQL and Redis containers from inside the
internal Compose network, including a real probe table write and
read back in PostgreSQL, a probe key write and read back in Redis,
the full booking contract under `REQUIRE_LIVE_INFRA=1` (vessel fit
422, cross season pricing, adjacent half open stays, the GiST
exclusion constraint, insufficient credit 402, concurrent debit
safety, late cancel fee and repeat cancel 409) against the live
api, PostgreSQL and Redis with no SQLite fallback, and then the
live behavior suite with zero skipped tests plus the UI logic
tests. Host evidence lives in `audit/live_compose_proof.txt` and
`audit/model_trial_*` once the host reruns them.

All code and fixtures are original and synthetic (seed=519238), with
zero real personal data. Licensing and provenance, including the AI
training and evaluation grant, are in `LICENSE_AND_PROVENANCE.md`.
