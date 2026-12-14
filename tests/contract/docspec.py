"""Reads CONTRACT.md, the answer key for the contract tests, and compares databases."""
import json
import os
import pathlib
import re

import psycopg

ROOT = pathlib.Path(__file__).resolve().parents[2]
DOC = (ROOT / "CONTRACT.md").read_text()
SERVER = "postgresql://localhost:5432"
FAKE_DBS = ["companion_fake_0", "companion_fake_a", "companion_fake_b", "companion_fake_c"]


def blocks(lang):
    return re.findall(rf"^```{lang}\n(.*?)^```$", DOC, re.M | re.S)


def doc_schema_sql():
    """The two schema blocks (part 1 and part 2); the third sql block is example rows."""
    return "\n".join(b for b in blocks("sql") if "create table" in b)


def json_examples():
    """Every JSON value in every json block, // comments removed."""
    out = []
    for block in blocks("json"):
        text = re.sub(r"^\s*//.*$", "", block, flags=re.M).strip()
        dec, pos = json.JSONDecoder(), 0
        while pos < len(text):
            value, end = dec.raw_decode(text, pos)
            out.append(value)
            pos = end
            while pos < len(text) and text[pos] in " \r\n\t,":
                pos += 1
    return out


def section(title):
    return DOC.split(f"\n## {title}\n", 1)[1].split("\n## ", 1)[0]


def table_rows(title):
    rows = [l for l in section(title).splitlines() if l.startswith("|")]
    return [[c.strip().replace("\\", "") for c in r.strip("|").split("|")] for r in rows[2:]]


class Scratch:
    """A throwaway database with a schema loaded, dropped on exit."""
    def __init__(self, sql, tag):
        self.name = f"companion_scratch_{tag}_{os.getpid()}"
        self.sql = sql

    def __enter__(self):
        with psycopg.connect(f"{SERVER}/postgres", autocommit=True) as c:
            c.execute(f'drop database if exists "{self.name}" with (force)')
            c.execute(f'create database "{self.name}"')
        with psycopg.connect(f"{SERVER}/{self.name}") as c:
            c.execute(self.sql)
        return self.name

    def __exit__(self, *exc):
        with psycopg.connect(f"{SERVER}/postgres", autocommit=True) as c:
            c.execute(f'drop database if exists "{self.name}" with (force)')


def columns(db):
    """{table: {column: (type, nullable, default, type with its size)}} for base tables."""
    q = """select c.table_name, c.column_name, c.udt_name, c.is_nullable, c.column_default,
             (select format_type(a.atttypid, a.atttypmod) from pg_attribute a
              where a.attrelid = c.table_name::regclass and a.attname = c.column_name)
           from information_schema.columns c join information_schema.tables t
             using (table_schema, table_name)
           where c.table_schema = 'public' and t.table_type = 'BASE TABLE'"""
    out = {}
    with psycopg.connect(f"{SERVER}/{db}") as c:
        for t, col, typ, null, default, sized in c.execute(q):
            out.setdefault(t, {})[col] = (typ, null == "YES", default, sized)
    return out


def constraints(db):
    q = """select conrelid::regclass::text, pg_get_constraintdef(oid) from pg_constraint
           where connamespace = 'public'::regnamespace"""
    ix = """select tablename, regexp_replace(indexdef, 'INDEX \\S+', 'INDEX') from pg_indexes
            where schemaname = 'public'"""
    views = """select viewname, definition from pg_views where schemaname = 'public'"""
    with psycopg.connect(f"{SERVER}/{db}") as c:
        return [sorted(c.execute(sql).fetchall()) for sql in (q, ix, views)]


def text_checks(db):
    """{(table, column): {values}} for every check that lists allowed strings."""
    q = """select conrelid::regclass::text, a.attname, pg_get_constraintdef(k.oid)
           from pg_constraint k join pg_attribute a
             on a.attrelid = k.conrelid and a.attnum = k.conkey[1]
           where k.contype = 'c' and k.connamespace = 'public'::regnamespace"""
    with psycopg.connect(f"{SERVER}/{db}") as c:
        return {(t, col): set(re.findall(r"'([^']*)'::text", d))
                for t, col, d in c.execute(q) if "::text" in d}


def extras(db):
    with psycopg.connect(f"{SERVER}/{db}") as c:
        ext = {r[0] for r in c.execute("select extname from pg_extension")}
        views = {r[0] for r in c.execute(
            "select table_name from information_schema.views where table_schema = 'public'")}
        version = [r[0] for r in c.execute("select version from schema_meta order by version")]
    return ext, views, version
