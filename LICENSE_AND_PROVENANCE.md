# License and provenance

## Provenance

Every line of code, test, prose and fixture data in this package is
original work written for this task. The marina, slips, owners,
vessels and stays are synthetic and generated deterministically from
seed=519238. No real boater, harbor, payment or production data is
included, and no credentials or personal data appear anywhere in the
package. The compliance scan in `audit/compliance_scan.txt` and the
machine readable inventory in `audit/spdx_inventory.json` are produced
by `verifier/compliance_scan.py`.

## Grant

This package is released under the MIT License in `LICENSE`. In
addition, the authors explicitly grant permission to use this package,
including the task instruction, workspace, reference and alternative
implementations, verifier and audit artifacts, for AI model training,
AI model evaluation and benchmarking, and to modify, adapt, translate
and redistribute it for those purposes, under the terms of the MIT
License.

## Dependency SPDX inventory

All dependencies are permissively licensed. There are zero GPL, AGPL,
LGPL or SSPL dependencies. The PostgreSQL driver is pg8000 under
BSD-3-Clause and the Redis driver is redis-py under MIT, chosen
specifically to keep the stack copyleft free. The machine readable
inventory in `audit/spdx_inventory.json` lists every direct and
transitive dependency: Python packages from the pinned lock file,
frontend packages from package-lock.json, and the runtime and
container images. The table below names the direct dependencies and
images; the generated inventory is the complete record.

| Dependency | Version | SPDX license | Role |
| --- | --- | --- | --- |
| Python | 3.12 | PSF-2.0 | backend runtime |
| FastAPI | 0.115.6 | MIT | backend framework |
| Uvicorn | 0.32.1 | BSD-3-Clause | ASGI server |
| Pydantic | 2.10.3 | MIT | FastAPI validation dependency |
| Starlette | 0.41.3 | BSD-3-Clause | FastAPI dependency |
| AnyIO | 4.7.0 | MIT | Starlette dependency |
| Click | 8.1.7 | BSD-3-Clause | Uvicorn dependency |
| h11 | 0.14.0 | MIT | Uvicorn dependency |
| pg8000 | 1.31.5 | BSD-3-Clause | PostgreSQL driver |
| redis-py | 5.2.1 | MIT | Redis cache driver |
| React | 18.3.1 | MIT | frontend |
| React DOM | 18.3.1 | MIT | frontend |
| Vite | 5.4.11 | MIT | frontend build |
| @vitejs/plugin-react | 4.3.4 | MIT | frontend build |
| TypeScript | 5.6.3 | Apache-2.0 | frontend build |
| @types/react | 18.3.12 | MIT | frontend types |
| @types/react-dom | 18.3.1 | MIT | frontend types |
| Node.js | 22 | MIT | frontend build runtime |
| PostgreSQL | 16 | PostgreSQL | database image |
| Redis | 7.2 | BSD-3-Clause | cache image |
| This package | 1.0.0 | MIT | original task code |
