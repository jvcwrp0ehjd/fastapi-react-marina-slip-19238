"""Package shape statistics for the delivered tree.

Reports the starting source size, orphan modules that no entry point
imports, the duplicate line rate across source files, and the textual
similarity between the reference and alternative patches. Orphan
detection follows real imports: Python modules reachable from the
backend entry points, and frontend modules reachable from main.tsx.
"""
import ast
import json
import os
import re
import sys
from collections import Counter
from difflib import SequenceMatcher

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
WORKSPACE = os.path.join(ROOT, "workspace")
SOURCE_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".css", ".sql", ".html"}
SKIP_NAMES = {"package-lock.json"}


def source_files():
    result = []
    for dirpath, dirnames, filenames in os.walk(WORKSPACE):
        dirnames[:] = [
            d for d in dirnames if d not in ("node_modules", "dist", "__pycache__")
        ]
        for filename in filenames:
            if filename in SKIP_NAMES:
                continue
            if os.path.splitext(filename)[1] in SOURCE_SUFFIXES:
                result.append(os.path.join(dirpath, filename))
    return sorted(result)


def python_orphans():
    backend = os.path.join(WORKSPACE, "backend")
    modules = {}
    for filename in os.listdir(backend):
        if filename.endswith(".py"):
            modules[filename[:-3]] = os.path.join(backend, filename)
    reachable = set()
    stack = ["main", "seed_marina"]
    while stack:
        name = stack.pop()
        if name in reachable or name not in modules:
            continue
        reachable.add(name)
        with open(modules[name], encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                if node.level and node.module:
                    stack.append(node.module.split(".")[0])
                elif node.module and node.module.startswith("workspace.backend."):
                    stack.append(node.module.split(".")[-1])
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("workspace.backend."):
                        stack.append(alias.name.split(".")[-1])
    return sorted(set(modules) - reachable - {"__init__"})


def frontend_orphans():
    src = os.path.join(WORKSPACE, "frontend", "src")
    files = []
    for dirpath, _dirnames, filenames in os.walk(src):
        for filename in filenames:
            if os.path.splitext(filename)[1] in (".ts", ".tsx", ".js", ".css"):
                files.append(os.path.join(dirpath, filename))

    def resolve(importer, spec):
        base = os.path.normpath(os.path.join(os.path.dirname(importer), spec))
        for candidate in (
            base,
            base + ".ts",
            base + ".tsx",
            base + ".js",
            base + ".css",
            os.path.join(base, "index.tsx"),
        ):
            if os.path.isfile(candidate):
                return candidate
        return None

    reachable = set()
    stack = [os.path.join(src, "main.tsx")]
    pattern = re.compile(r"""from\s+["'](\.[^"']+)["']|import\s+["'](\.[^"']+)["']""")
    while stack:
        current = stack.pop()
        if current in reachable or not os.path.isfile(current):
            continue
        reachable.add(current)
        with open(current, encoding="utf-8") as handle:
            text = handle.read()
        for match in pattern.finditer(text):
            spec = match.group(1) or match.group(2)
            target = resolve(current, spec)
            if target:
                stack.append(target)
    return sorted(
        os.path.relpath(path, ROOT) for path in files if path not in reachable
    )


def duplicate_line_rate(files):
    counter = Counter()
    total = 0
    for path in files:
        with open(path, encoding="utf-8", errors="ignore") as handle:
            for line in handle:
                stripped = line.strip()
                if len(stripped) < 4:
                    continue
                counter[stripped] += 1
                total += 1
    duplicates = sum(count - 1 for count in counter.values() if count > 1)
    return round(duplicates / total, 4) if total else 0.0


def patch_similarity():
    with open(
        os.path.join(ROOT, "solution", "reference.patch"), encoding="utf-8"
    ) as handle:
        reference = handle.read()
    with open(
        os.path.join(ROOT, "solution", "alt_impl.patch"), encoding="utf-8"
    ) as handle:
        alternative = handle.read()
    return round(SequenceMatcher(None, reference, alternative).ratio(), 4)


def main():
    files = source_files()
    src_bytes = sum(os.path.getsize(path) for path in files)
    py_orphans = python_orphans()
    fe_orphans = frontend_orphans()
    stats = {
        "src_files": len(files),
        "src_bytes": src_bytes,
        "orphan_modules": len(py_orphans) + len(fe_orphans),
        "python_orphans": py_orphans,
        "frontend_orphans": fe_orphans,
        "duplicate_line_rate": duplicate_line_rate(files),
        "patch_similarity": patch_similarity(),
    }
    print(json.dumps(stats, indent=2, sort_keys=True))
    ok = (
        stats["src_files"] >= 12
        and stats["src_bytes"] >= 52 * 1024
        and stats["orphan_modules"] == 0
        and stats["duplicate_line_rate"] <= 0.20
        and stats["patch_similarity"] < 0.45
    )
    print("package stats ok:", ok)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
