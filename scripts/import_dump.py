"""Importe le dump MariaDB de l'AFI (phpMyAdmin) dans une base SQLite de développement.

Usage :
    python scripts/import_dump.py <chemin/afi.sql> [data/afi.db]

Pourquoi : en local, MariaDB n'est pas toujours disponible. Le service lit les
données via SQLAlchemy (DATABASE_URL), donc la même application fonctionne
ensuite sur MariaDB en production sans changer le code.

Le script traite uniquement les instructions présentes dans le dump :
CREATE TABLE, INSERT INTO et ALTER TABLE (clés et index). Le reste est ignoré.
"""
from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path


def iter_statements(sql: str):
    """Découpe le dump en instructions, en respectant les chaînes et les échappements MySQL."""
    buf: list[str] = []
    in_str = False
    i, n = 0, len(sql)
    while i < n:
        c = sql[i]
        if in_str:
            buf.append(c)
            if c == "\\" and i + 1 < n:
                buf.append(sql[i + 1])
                i += 2
                continue
            if c == "'":
                in_str = False
        else:
            if c == "'":
                in_str = True
                buf.append(c)
            elif c == "-" and sql.startswith("--", i):
                j = sql.find("\n", i)
                i = n if j == -1 else j + 1
                continue
            elif c == "/" and sql.startswith("/*", i):
                j = sql.find("*/", i)
                i = n if j == -1 else j + 2
                continue
            elif c == ";":
                stmt = "".join(buf).strip()
                if stmt:
                    yield stmt
                buf = []
            else:
                buf.append(c)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        yield tail


_MYSQL_ESCAPES = {"n": "\n", "r": "\r", "t": "\t", "0": "\0", "Z": "\x1a", "b": "\b"}


def convert_literals(stmt: str) -> str:
    """Convertit les chaînes MySQL ('l\\'id', '\\r\\n') en chaînes SQLite ('l''id', vrais retours à la ligne)."""
    out: list[str] = []
    i, n = 0, len(stmt)
    while i < n:
        c = stmt[i]
        if c != "'":
            out.append(c)
            i += 1
            continue
        i += 1
        val: list[str] = []
        while i < n:
            c = stmt[i]
            if c == "\\" and i + 1 < n:
                nxt = stmt[i + 1]
                val.append(_MYSQL_ESCAPES.get(nxt, nxt))
                i += 2
            elif c == "'":
                if i + 1 < n and stmt[i + 1] == "'":
                    val.append("'")
                    i += 2
                else:
                    i += 1
                    break
            else:
                val.append(c)
                i += 1
        out.append("'" + "".join(val).replace("'", "''") + "'")
    return "".join(out)


def convert_create(stmt: str) -> str:
    s = stmt.replace("`", '"')
    s = re.sub(r"\)\s*ENGINE=.*$", ")", s, flags=re.S)
    s = re.sub(r"\s+(UNSIGNED|unsigned)", "", s)
    s = re.sub(r"\s+CHARACTER SET \w+", "", s)
    s = re.sub(r"\s+COLLATE \w+", "", s)
    s = re.sub(r"\s+ON UPDATE current_timestamp\(\)", "", s, flags=re.I)
    s = re.sub(r"current_timestamp\(\)", "CURRENT_TIMESTAMP", s, flags=re.I)
    s = re.sub(r"\s+COMMENT '(?:[^'\\]|\\.)*'", "", s)
    s = re.sub(r"\benum\([^)]*\)", "TEXT", s, flags=re.I)
    return s


def convert_alter(stmt: str) -> list[str]:
    """ALTER TABLE ... ADD PRIMARY/UNIQUE KEY/KEY → CREATE [UNIQUE] INDEX."""
    m = re.match(r"ALTER TABLE `(\w+)`", stmt)
    if not m:
        return []
    table = m.group(1)
    out = []
    for kind, name, cols in re.findall(r"ADD (PRIMARY KEY|UNIQUE KEY|KEY)\s*(?:`(\w+)`)?\s*\(([^)]*)\)", stmt):
        cols = cols.replace("`", '"')
        idx = f"{table}_{name or 'pk'}"
        unique = "UNIQUE " if kind in ("PRIMARY KEY", "UNIQUE KEY") else ""
        out.append(f'CREATE {unique}INDEX IF NOT EXISTS "{idx}" ON "{table}" ({cols})')
    return out


def main(src: str, dst: str) -> None:
    sql = Path(src).read_text(encoding="utf-8")
    dst_path = Path(dst)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    if dst_path.exists():
        dst_path.unlink()
    con = sqlite3.connect(dst_path)
    stats = {"create": 0, "insert": 0, "index": 0}
    errors = 0
    for stmt in iter_statements(sql):
        head = stmt.lstrip()[:12].upper()
        try:
            if head.startswith("CREATE TABLE"):
                con.execute(convert_create(stmt))
                stats["create"] += 1
            elif head.startswith("INSERT INTO"):
                con.execute(convert_literals(stmt.replace("`", '"')))
                stats["insert"] += 1
            elif head.startswith("ALTER TABLE"):
                for idx in convert_alter(stmt):
                    con.execute(idx)
                    stats["index"] += 1
        except sqlite3.Error as exc:
            errors += 1
            print(f"[erreur] {exc} :: {stmt[:120]!r}", file=sys.stderr)
    con.commit()
    print(f"Import terminé : {stats}, erreurs={errors}")
    for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
        count = con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        print(f"  {table:<25} {count:>6} lignes")
    con.close()
    if errors:
        sys.exit(1)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "data/afi.db")
