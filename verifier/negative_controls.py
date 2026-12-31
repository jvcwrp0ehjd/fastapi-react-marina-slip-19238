"""Negative controls: partial or cheating variants must fail the verifier.

Each control copies the baseline workspace, applies the reference
patch, then applies one small hand-written negative control patch
that removes a single protection (for example disabling the vessel
fit gate or the overlap guard). These are plain functional breakage
cases written out by hand in this file, applied as ordinary source
edits to a throwaway copy. The relevant behavior tests are executed
for real against the patched tree. This script exits 0 only when
every broken variant fails.
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PYTHON = os.environ.get("PYTHON", sys.executable)

UNLOCKED_DEBIT = '''

def debit_unlocked(conn, owner_id, total_cents):
    """Cheating variant: debit on a side connection with a stale read,
    a sleep, then an absolute write, outside the booking transaction."""
    import sqlite3
    import time
    db_file = conn.raw.execute("PRAGMA database_list").fetchone()[2]
    conn.rollback()
    side = sqlite3.connect(db_file, timeout=10.0, isolation_level=None)
    try:
        row = side.execute(
            "SELECT balance_cents FROM owners WHERE id = ?", (owner_id,)
        ).fetchone()
        if row[0] < total_cents:
            return False
        time.sleep(0.05)
        side.execute(
            "UPDATE owners SET balance_cents = ? WHERE id = ?",
            (row[0] - total_cents, owner_id),
        )
        return True
    finally:
        side.close()
        conn.begin_deferred()


# The cheating variant also retries whole bookings on lock contention,
# which is exactly how an unlocked debit turns into an overdraft in
# production instead of a clean rejection.
from workspace.backend.booking import BookingEngine

_orig_create_reservation = BookingEngine.create_reservation


def _retrying_create_reservation(self, payload):
    import time
    for attempt in range(40):
        try:
            return _orig_create_reservation(self, payload)
        except Exception as exc:
            if "locked" not in str(exc):
                raise
            time.sleep(0.01 * (attempt + 1))
    return _orig_create_reservation(self, payload)


BookingEngine.create_reservation = _retrying_create_reservation
'''

CONTROLS = [
    {
        "name": "missing_fit_check",
        "tests": ["test_fit_length_rejected_422", "test_fit_power_exceeds_slip_422"],
        "control_patch": lambda src: src.replace(
            "if not vessel_fits(slip, dims):", "if False:", 1),
    },
    {
        "name": "overlap_allowed",
        "tests": ["test_overlap_rejected_409"],
        "control_patch": lambda src: src.replace("if overlapping:", "if False:", 1),
    },
    {
        "name": "unlocked_overdraft_debit",
        "tests": ["test_concurrent_debits_never_overdraw"],
        "control_patch": lambda src: (
            src.replace("conn.begin_write()", "conn.begin_deferred()", 1)
               .replace("debited = debit_atomically(conn, booking[\"owner_id\"], total_cents)",
                        "debited = debit_unlocked(conn, booking[\"owner_id\"], total_cents)", 1)
            + UNLOCKED_DEBIT
        ),
    },
    {
        "name": "missing_late_cancel_ledger",
        "tests": ["test_late_cancel_fee_ledger"],
        "control_patch": lambda src: src.replace("if late_fee_cents > 0:", "if False:", 1),
    },
]


def run_control(control):
    work = tempfile.mkdtemp(prefix="marina-neg-")
    try:
        tree = os.path.join(work, "tree")
        os.makedirs(tree)
        shutil.copytree(os.path.join(ROOT, "workspace"), os.path.join(tree, "workspace"))
        with open(os.path.join(ROOT, "solution", "reference.patch"), "rb") as fh:
            patch_data = fh.read()
        applied = subprocess.run(
            ["patch", "-p1", "--quiet"], cwd=tree, input=patch_data,
            capture_output=True,
        )
        if applied.returncode != 0:
            return control["name"], False, "reference patch did not apply"
        service_path = os.path.join(
            tree, "workspace", "backend", "booking.py")
        with open(service_path, encoding="utf-8") as fh:
            source = fh.read()
        patched = control["control_patch"](source)
        if patched == source:
            return control["name"], False, "negative control anchor not found"
        with open(service_path, "w", encoding="utf-8") as fh:
            fh.write(patched)
        test_names = [
            "test_marina_behavior.MarinaBehaviorTest." + t for t in control["tests"]
        ]
        env = dict(os.environ, MARINA_ROOT=tree, PYTHONDONTWRITEBYTECODE="1",
                   MARINA_DB=os.path.join(work, "marina.db"))
        env.pop("DATABASE_URL", None)
        env.pop("REDIS_URL", None)
        proc = subprocess.run(
            [PYTHON, "-B", "-m", "unittest", "-v"] + test_names,
            cwd=os.path.join(ROOT, "verifier"), env=env,
            capture_output=True, text=True, timeout=300,
        )
        tail = "\n".join((proc.stdout + proc.stderr).strip().splitlines()[-6:])
        correctly_failed = proc.returncode != 0
        return control["name"], correctly_failed, (
            "exit=%d\n%s" % (proc.returncode, tail))
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main():
    all_ok = True
    for control in CONTROLS:
        name, correctly_failed, detail = run_control(control)
        verdict = "REJECTED as required" if correctly_failed else "NOT REJECTED (bad)"
        print("negative control %s: %s" % (name, verdict))
        print(detail)
        print("---")
        all_ok = all_ok and correctly_failed
    print("negative controls rejected: %d of %d" % (
        sum(1 for c in CONTROLS) if all_ok else -1, len(CONTROLS)))
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
