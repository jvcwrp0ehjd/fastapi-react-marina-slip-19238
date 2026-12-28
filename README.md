# FastAPI and React marina slip reservations

A complete B5 full stack feature development task package. A community
marina needs wet slip and shore power reservations with vessel fit
gating, overlap protection, seasonal pricing, atomic harbor credit
debits, late cancel fees and monthly statements, in FastAPI plus
React 18 with PostgreSQL 16 in Compose and a deterministic SQLite mode
for offline verification.

Start with `instruction.md`. The baseline lives in `workspace/`, the
reference solution in `solution/`, a second structurally different
implementation in `solution/alt_impl/`, the behavior verifier in
`verifier/`, and real executed evidence in `audit/`.

Quick checks, offline with Python 3.12 and Node:

```bash
bash verifier/run_verifier.sh reference
bash verifier/run_verifier.sh alt
bash verifier/run_verifier.sh nop
python3 verifier/negative_controls.py
python3 verifier/compliance_scan.py
sha256sum -c audit/SHA256SUMS
```

Container run:

```bash
docker compose up --build
```

Then open http://localhost:8000 for the slip map UI.

All code and fixtures are original and synthetic (seed=519238), with
zero real personal data. Licensing and provenance, including the AI
training and evaluation grant, are in `LICENSE_AND_PROVENANCE.md`.
