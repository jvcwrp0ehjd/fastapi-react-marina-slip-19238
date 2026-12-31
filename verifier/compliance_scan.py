"""Compliance and SPDX scan over the delivered tree.

The inventory covers every direct and transitive dependency that ships:
Python packages come from workspace/backend/requirements.lock.txt with
a license recorded for each pinned entry, frontend packages come from
package-lock.json where npm records the license per package, and the
runtime and container images are listed explicitly. The scan also
checks for secret shaped strings, personal data patterns, banned
punctuation in prose, duplicated files and fabricated trial records.

Usage: python3 verifier/compliance_scan.py [--out-dir DIR]
Without --out-dir the inventory is written to audit/spdx_inventory.json.
With --out-dir it is written there instead, so checkpoint runs never
dirty the delivered tree.
"""
import argparse
import hashlib
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

PYTHON_LICENSES = {
    "annotated-types": "MIT",
    "anyio": "MIT",
    "asn1crypto": "MIT",
    "click": "BSD-3-Clause",
    "fastapi": "MIT",
    "h11": "MIT",
    "idna": "BSD-3-Clause",
    "pg8000": "BSD-3-Clause",
    "pydantic": "MIT",
    "pydantic-core": "MIT",
    "python-dateutil": "Apache-2.0 AND BSD-3-Clause",
    "redis": "MIT",
    "scramp": "MIT-0",
    "six": "MIT",
    "sniffio": "MIT OR Apache-2.0",
    "starlette": "BSD-3-Clause",
    "typing-extensions": "PSF-2.0",
    "uvicorn": "BSD-3-Clause",
}

RUNTIME_INVENTORY = [
    {"name": "python", "version": "3.12", "license": "PSF-2.0",
     "use": "backend runtime image"},
    {"name": "node", "version": "22", "license": "MIT",
     "use": "frontend build runtime image"},
    {"name": "postgresql", "version": "16", "license": "PostgreSQL",
     "use": "database image"},
    {"name": "redis", "version": "7.2", "license": "BSD-3-Clause",
     "use": "cache image"},
    {"name": "this package", "version": "1.0.0", "license": "MIT",
     "use": "original task code"},
]

COPYLEFT = re.compile(r"\b(GPL|AGPL|LGPL|SSPL|EUPL)\b")
SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|secret|token)\s*[:=]\s*['\"][^'\"]{8,}['\"]"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
]
PII_PATTERNS = [
    re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    re.compile(r"\b[A-Za-z0-9._%+-]+@(?!example\.)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
]
BANNED_PUNCTUATION = ["\u2014", "\u2013", "\u2022", "\u2192"]
BOLD_LABEL = re.compile(r"^\s*[-*]\s+\*\*[^*]+\*\*:", re.MULTILINE)
# A model_trial.py script is always a fabricated trial. The log and
# report names are only legitimate as host written evidence under
# audit/, and trace.jsonl only as the milestone trace under
# milestones/; anywhere else they are fabricated trial records.
FAKE_TRIAL_NAMES = {
    "model_trial.py",
    "model_trial_log.jsonl",
    "model_trial_report.md",
    "trace.jsonl",
}
HOST_EVIDENCE_DIRS = {
    "model_trial_log.jsonl": "audit",
    "model_trial_report.md": "audit",
    "trace.jsonl": "milestones",
}
SKIP_DIRS = {".git", "node_modules", "dist", "__pycache__"}
TEXT_SUFFIXES = {
    ".py", ".ts", ".tsx", ".js", ".mjs", ".json", ".md", ".txt",
    ".yml", ".yaml", ".sql", ".sh", ".html", ".css", ".patch", ".toml",
}


def python_inventory(hits):
    path = os.path.join(ROOT, "workspace", "backend", "requirements.lock.txt")
    entries = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            name, _, version = line.partition("==")
            license_name = PYTHON_LICENSES.get(name)
            if license_name is None:
                hits.append("no SPDX license recorded for python package " + name)
                license_name = "UNKNOWN"
            entries.append(
                {
                    "name": name,
                    "version": version,
                    "license": license_name,
                    "use": "python dependency, pinned in requirements.lock.txt",
                }
            )
    return entries


def frontend_inventory(hits):
    path = os.path.join(ROOT, "workspace", "frontend", "package-lock.json")
    with open(path, encoding="utf-8") as handle:
        lock = json.load(handle)
    entries = []
    for location, meta in sorted(lock.get("packages", {}).items()):
        if not location:
            continue
        name = location.split("node_modules/")[-1]
        license_name = meta.get("license")
        if not license_name:
            hits.append("no SPDX license recorded for frontend package " + name)
            license_name = "UNKNOWN"
        entries.append(
            {
                "name": name,
                "version": meta.get("version", ""),
                "license": license_name,
                "use": "frontend dependency, pinned in package-lock.json",
            }
        )
    return entries


def scan_tree(hits):
    scanned = 0
    hashes = {}
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for filename in filenames:
            path = os.path.join(dirpath, filename)
            rel = os.path.relpath(path, ROOT)
            if filename in FAKE_TRIAL_NAMES:
                allowed_dir = HOST_EVIDENCE_DIRS.get(filename)
                parent = os.path.dirname(rel)
                if allowed_dir is None or parent != allowed_dir:
                    hits.append(
                        "fabricated trial record present: " + rel
                    )
            if rel.startswith(os.path.join("audit", "")):
                continue
            if filename.endswith((".db", ".db-wal", ".db-shm", ".pyc")):
                continue
            with open(path, "rb") as handle:
                digest = hashlib.sha256(handle.read()).hexdigest()
            if os.path.getsize(path) > 0:
                hashes.setdefault(digest, []).append(rel)
            suffix = os.path.splitext(filename)[1]
            if suffix not in TEXT_SUFFIXES and filename not in (
                "Dockerfile", "LICENSE", "requirements.txt",
                "requirements.lock.txt", ".dockerignore", ".gitignore",
            ):
                continue
            if rel == os.path.join("verifier", "compliance_scan.py"):
                continue
            if filename == "package-lock.json":
                continue
            with open(path, encoding="utf-8", errors="ignore") as handle:
                text = handle.read()
            scanned += 1
            for pattern in SECRET_PATTERNS + PII_PATTERNS:
                for match in pattern.finditer(text):
                    hits.append(
                        "%s: pattern hit %r" % (rel, match.group(0)[:40])
                    )
            for char in BANNED_PUNCTUATION:
                if char in text:
                    hits.append(
                        "%s: banned punctuation U+%04X" % (rel, ord(char))
                    )
            if suffix in (".md", ".txt", ".yaml", ".yml"):
                if BOLD_LABEL.search(text):
                    hits.append(rel + ": bold label bullet list")
    for digest, paths in sorted(hashes.items()):
        if len(paths) > 1:
            hits.append("duplicate files: " + ", ".join(sorted(paths)))
    return scanned


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args(argv)
    hits = []
    dependencies = (
        python_inventory(hits) + frontend_inventory(hits) + RUNTIME_INVENTORY
    )
    copyleft = [d for d in dependencies if COPYLEFT.search(d["license"])]
    for entry in copyleft:
        hits.append(
            "copyleft dependency %s %s" % (entry["name"], entry["license"])
        )
    scanned = scan_tree(hits)
    out_dir = args.out_dir or os.path.join(ROOT, "audit")
    os.makedirs(out_dir, exist_ok=True)
    inventory = {
        "generated_by": "verifier/compliance_scan.py",
        "seed": 519238,
        "dependencies": dependencies,
        "dependency_count": len(dependencies),
        "copyleft_dependency_count": len(copyleft),
        "files_scanned": scanned,
        "hits": hits,
    }
    with open(
        os.path.join(out_dir, "spdx_inventory.json"), "w", encoding="utf-8"
    ) as handle:
        json.dump(inventory, handle, indent=2)
        handle.write("\n")
    print("files scanned: %d" % scanned)
    print("dependencies inventoried: %d" % len(dependencies))
    print("copyleft dependencies: %d" % len(copyleft))
    print("compliance hits: %d" % len(hits))
    for hit in hits:
        print("HIT " + hit)
    print(
        "licenses present: "
        + ", ".join(sorted({d["license"] for d in dependencies}))
    )
    return 0 if not hits else 1


if __name__ == "__main__":
    sys.exit(main())
