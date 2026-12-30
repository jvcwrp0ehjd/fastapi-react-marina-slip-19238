"""Seed the deterministic synthetic marina fixtures (seed=519238).

Run as a module from the repository root or as a plain script. The
summary printed here is the same dictionary init_db returns, so a
fresh database and an already seeded database are easy to tell apart
in logs.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from workspace.backend.config import load_settings  # noqa: E402
from workspace.backend.store import init_db  # noqa: E402


def main():
    settings = load_settings()
    summary = init_db(settings=settings)
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
