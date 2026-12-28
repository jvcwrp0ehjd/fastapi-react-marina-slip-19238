"""Compliance and SPDX scan over the delivered tree.

Checks for secret shaped strings, real looking personal data patterns,
and copyleft license identifiers in dependency manifests. Writes
audit/spdx_inventory.json and prints a zero hit summary when clean.
"""
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

SPDX_INVENTORY = [
    {"name": "python", "version": "3.12", "license": "PSF-2.0", "use": "runtime"},
    {"name": "fastapi", "version": "0.115.6", "license": "MIT", "use": "backend framework"},
    {"name": "uvicorn", "version": "0.32.1", "license": "BSD-3-Clause", "use": "ASGI server"},
    {"name": "pydantic", "version": "2.10.3", "license": "MIT", "use": "validation"},
    {"name": "starlette", "version": "0.41.3", "license": "BSD-3-Clause", "use": "fastapi dependency"},
    {"name": "anyio", "version": "4.7.0", "license": "MIT", "use": "starlette dependency"},
    {"name": "click", "version": "8.1.7", "license": "BSD-3-Clause", "use": "uvicorn dependency"},
    {"name": "h11", "version": "0.14.0", "license": "MIT", "use": "uvicorn dependency"},
    {"name": "pg8000", "version": "1.31.5", "license": "BSD-3-Clause", "use": "PostgreSQL driver"},
    {"name": "react", "version": "18.3.1", "license": "MIT", "use": "frontend"},
    {"name": "react-dom", "version": "18.3.1", "license": "MIT", "use": "frontend"},
    {"name": "vite", "version": "5.4.11", "license": "MIT", "use": "frontend build"},
    {"name": "@vitejs/plugin-react", "version": "4.3.4", "license": "MIT", "use": "frontend build"},
    {"name": "typescript", "version": "5.6.3", "license": "Apache-2.0", "use": "frontend build"},
    {"name": "@types/react", "version": "18.3.12", "license": "MIT", "use": "frontend types"},
    {"name": "@types/react-dom", "version": "18.3.1", "license": "MIT", "use": "frontend types"},
    {"name": "node", "version": "22", "license": "MIT", "use": "frontend build runtime"},
    {"name": "postgresql", "version": "16", "license": "PostgreSQL", "use": "database image"},
    {"name": "this package", "version": "1.0.0", "license": "MIT", "use": "original task code"},
]

COPYLEFT = re.compile(r"\b(GPL|AGPL|LGPL|MPL|EUPL|SSPL)\b")
SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['\"][^'\"]{8,}['\"]"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
]
PII_PATTERNS = [
    re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    re.compile(r"\b[A-Za-z0-9._%+-]+@(?!example\.)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
]

SKIP_DIRS = {".git", "node_modules", "dist", "__pycache__"}
TEXT_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".mjs", ".json", ".md", ".txt",
                 ".yml", ".yaml", ".sql", ".sh", ".html", ".css", ".patch"}


def scan():
    hits = []
    scanned = 0
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for filename in filenames:
            path = os.path.join(dirpath, filename)
            rel = os.path.relpath(path, ROOT)
            if os.path.splitext(filename)[1] not in TEXT_SUFFIXES and filename not in (
                "Dockerfile", "LICENSE", "requirements.txt",
            ):
                continue
            if rel.startswith(os.path.join("audit", "")) or rel == os.path.join(
                "verifier", "compliance_scan.py"
            ):
                continue
            with open(path, encoding="utf-8", errors="ignore") as fh:
                text = fh.read()
            scanned += 1
            for pattern in SECRET_PATTERNS + PII_PATTERNS:
                for match in pattern.finditer(text):
                    hits.append("%s: pattern hit %r" % (rel, match.group(0)[:40]))
            if filename in ("requirements.txt", "package.json"):
                for match in COPYLEFT.finditer(text):
                    hits.append("%s: copyleft identifier %s" % (rel, match.group(0)))
    copyleft_deps = [d for d in SPDX_INVENTORY
                     if COPYLEFT.search(d["license"])]
    return scanned, hits, copyleft_deps


def main():
    scanned, hits, copyleft_deps = scan()
    inventory = {
        "generated_by": "verifier/compliance_scan.py",
        "seed": 519238,
        "dependencies": SPDX_INVENTORY,
        "copyleft_dependency_count": len(copyleft_deps),
        "files_scanned": scanned,
        "secret_or_pii_hits": hits,
    }
    audit_dir = os.path.join(ROOT, "audit")
    os.makedirs(audit_dir, exist_ok=True)
    with open(os.path.join(audit_dir, "spdx_inventory.json"), "w", encoding="utf-8") as fh:
        json.dump(inventory, fh, indent=2)
        fh.write("\n")
    print("files scanned: %d" % scanned)
    print("dependencies inventoried: %d" % len(SPDX_INVENTORY))
    print("copyleft dependencies: %d" % len(copyleft_deps))
    print("secret or PII pattern hits: %d" % len(hits))
    for hit in hits:
        print("HIT " + hit)
    print("licenses present: " + ", ".join(
        sorted({d["license"] for d in SPDX_INVENTORY})))
    return 0 if not hits and not copyleft_deps else 1


if __name__ == "__main__":
    sys.exit(main())
