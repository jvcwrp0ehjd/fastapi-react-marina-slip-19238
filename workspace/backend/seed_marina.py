"""Seed the deterministic synthetic marina fixtures (seed=519238)."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from workspace.backend.store import init_db  # noqa: E402

if __name__ == "__main__":
    print(json.dumps(init_db(os.environ.get("MARINA_DB", "marina.db")), sort_keys=True))
