"""将本地数据源编译到一个新的 SQLite 文件中。"""

import csv
import io
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from zipfile import ZipFile

from .english import FORM_NAMES, TOKEN, clean, exchange, key, root_rows

SCHEMA = """
CREATE TABLE words (
    lookup TEXT, word TEXT, phonetic TEXT, translation TEXT, definition TEXT,
    stars INTEGER, tags TEXT, exchange TEXT, frequency INTEGER
);
CREATE TABLE inflections (form TEXT, lemma TEXT, code TEXT);
CREATE TABLE parts (word TEXT, kind TEXT, part TEXT, meaning TEXT);
CREATE TABLE examples (english TEXT, chinese TEXT, credit TEXT);
CREATE TABLE tokens (token TEXT, example_id INTEGER);
CREATE TABLE metadata (name TEXT PRIMARY KEY, value TEXT);
"""
INDEXES = """
CREATE INDEX word_idx ON words(lookup);
CREATE INDEX form_idx ON inflections(form);
CREATE INDEX part_idx ON parts(word);
CREATE INDEX token_idx ON tokens(token, example_id);
"""


def _number(value: str) -> int:
    return int(value) if value.isdecimal() and len(value) < 10 else 0


def _words(db: sqlite3.Connection, path: Path) -> int:
    count = 0
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        if not {"word", "translation"}.issubset(reader.fieldnames or []):
            raise ValueError("CSV 缺少 word 或 translation 字段")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"CSV 第 {reader.line_num} 行列数不正确")
            word = clean(row["word"])
            if not word or not (row["translation"].strip() or row.get("definition", "").strip()):
                continue
            lookup = key(word)
            changes = row.get("exchange", "")
            db.execute(
                "INSERT INTO words VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    lookup,
                    word,
                    row.get("phonetic", ""),
                    row["translation"],
                    row.get("definition", ""),
                    _number(row.get("collins", "")),
                    row.get("tag", ""),
                    changes,
                    _number(row.get("frq", "")),
                ),
            )
            if changes:
                for code, form in exchange(changes).items():
                    if code in FORM_NAMES and key(form) != lookup:
                        db.execute(
                            "INSERT INTO inflections VALUES (?,?,?)", (key(form), lookup, code)
                        )
            count += 1
    if not count:
        raise ValueError("CSV 没有可用词条")
    return count


def _examples(db: sqlite3.Connection, path: Path) -> int:
    count = 0
    with ZipFile(path) as archive:
        if "cmn.txt" not in archive.namelist():
            raise ValueError("例句压缩包缺少 cmn.txt")
        if archive.getinfo("cmn.txt").file_size > 64 * 1024**2:
            raise ValueError("例句文件过大")
        with archive.open("cmn.txt") as raw, io.TextIOWrapper(raw, encoding="utf-8-sig") as f:
            for line in f:
                values = line.rstrip().split("\t", 2)
                if len(values) != 3 or not all(values):
                    continue
                en, zh, credit = map(clean, values)
                row = db.execute("INSERT INTO examples VALUES (?,?,?)", (en, zh, credit))
                db.executemany(
                    "INSERT INTO tokens VALUES (?,?)",
                    ((word, row.lastrowid) for word in set(TOKEN.findall(key(en)))),
                )
                count += 1
    if not count:
        raise ValueError("未读到双语例句")
    return count


def build(path: Path, csv_path: Path, roots: Path | None, examples: Path | None) -> dict:
    with closing(sqlite3.connect(path)) as db, db:
        # 仅写临时数据库，建完索引并关闭后才会替换原文件。
        db.executescript(SCHEMA)
        stats = {"words": _words(db, csv_path), "examples": 0, "roots": 0}
        if roots:
            data = json.loads(roots.read_text(encoding="utf-8-sig"))
            if not isinstance(data, dict):
                raise ValueError("词根数据应为 JSON 对象")
            try:
                db.executemany("INSERT INTO parts VALUES (?,?,?,?)", root_rows(data))
            except (KeyError, TypeError, AttributeError) as exc:
                raise ValueError("词根数据格式不正确") from exc
            stats["roots"] = db.execute("SELECT count(DISTINCT word) FROM parts").fetchone()[0]
        if examples:
            stats["examples"] = _examples(db, examples)
        db.executemany("INSERT INTO metadata VALUES (?,?)", stats.items())
        db.executescript(INDEXES)
        return stats
