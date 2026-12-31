"""Load the single SQL schema file for PostgreSQL and SQLite.

workspace/db/schema.sql is the only schema definition in the package.
PostgreSQL executes it as written. The offline SQLite mode derives its
tables from the same text with a small, explicit translation: serial
primary keys become integer primary keys, double precision becomes
real, timestamptz becomes text, and PostgreSQL only statements (the extension and the exclusion
constraint block) are skipped. One source file means the two modes can
never drift apart through a duplicated schema copy.
"""
import os
import re

SCHEMA_PATH = os.path.join(
    os.path.dirname(__file__), "..", "db", "schema.sql"
)


def read_schema_text(path=None):
    with open(path or SCHEMA_PATH, encoding="utf-8") as handle:
        return handle.read()


def split_statements(text):
    """Split SQL on semicolons outside quotes and dollar quoted blocks."""
    statements = []
    current = []
    index = 0
    in_single = False
    dollar_tag = None
    while index < len(text):
        char = text[index]
        if dollar_tag is not None:
            if text.startswith(dollar_tag, index):
                current.append(dollar_tag)
                index += len(dollar_tag)
                dollar_tag = None
                continue
            current.append(char)
            index += 1
            continue
        if in_single:
            current.append(char)
            if char == "'":
                if index + 1 < len(text) and text[index + 1] == "'":
                    current.append("'")
                    index += 2
                    continue
                in_single = False
            index += 1
            continue
        if char == "'":
            in_single = True
            current.append(char)
            index += 1
            continue
        if char == "$":
            found = re.match(r"\$[A-Za-z_][A-Za-z0-9_]*\$|\$\$", text[index:])
            if found:
                dollar_tag = found.group(0)
                current.append(dollar_tag)
                index += len(dollar_tag)
                continue
        if char == ";":
            statement = "".join(current).strip()
            if statement:
                statements.append(statement)
            current = []
            index += 1
            continue
        current.append(char)
        index += 1
    tail = "".join(current).strip()
    if tail:
        statements.append(tail)
    return statements


def _strip_comments(statement):
    lines = []
    for line in statement.splitlines():
        stripped = line.strip()
        if stripped.startswith("--"):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def postgres_statements(path=None):
    result = []
    for statement in split_statements(read_schema_text(path)):
        cleaned = _strip_comments(statement)
        if cleaned:
            result.append(cleaned)
    return result


def sqlite_statements(path=None):
    result = []
    for statement in postgres_statements(path):
        upper = statement.upper()
        if upper.startswith("CREATE EXTENSION"):
            continue
        if upper.startswith("DO ") or upper.startswith("DO\n"):
            continue
        translated = re.sub(
            r"\bSERIAL\s+PRIMARY\s+KEY\b",
            "INTEGER PRIMARY KEY",
            statement,
            flags=re.IGNORECASE,
        )
        translated = re.sub(
            r"\bDOUBLE\s+PRECISION\b", "REAL", translated, flags=re.IGNORECASE
        )
        translated = re.sub(
            r"\bTIMESTAMPTZ\b", "TEXT", translated, flags=re.IGNORECASE
        )
        result.append(translated)
    return result
