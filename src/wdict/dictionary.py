"""离线查询。这里只读取索引，不执行安装或网络操作。"""

import re
import sqlite3
from pathlib import Path

from .english import FORM_NAMES, NOTES, TAGS, TOKEN, Entry, Example, clean, exchange, key, senses


def connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def _word(db: sqlite3.Connection, word: str) -> sqlite3.Row | None:
    return db.execute(
        "SELECT * FROM words WHERE lookup=? ORDER BY word=? DESC, stars DESC LIMIT 1",
        (key(word), word),
    ).fetchone()


def _resolve(db: sqlite3.Connection, query: str) -> tuple[sqlite3.Row | None, str]:
    exact = _word(db, query)
    changes = exchange(exact["exchange"]) if exact else {}
    lemma = changes.get("0")
    if exact and (not lemma or key(lemma) == key(query)):
        return exact, ""

    # 反向索引也支持 CSV 只收录原形的情况。歧义时优先常用原形。
    base = db.execute(
        """
        SELECT w.* FROM inflections AS i JOIN words AS w ON w.lookup=i.lemma
        WHERE i.form=? ORDER BY w.stars DESC, w.lookup=? DESC,
        w.frequency=0, w.frequency LIMIT 1
    """,
        (key(query), key(lemma or "")),
    ).fetchone()
    if not base and lemma:
        base = _word(db, lemma)
    if not base:
        return exact, ""
    forms = exchange(base["exchange"])
    labels = [name for code, name in FORM_NAMES.items() if key(forms.get(code, "")) == key(query)]
    if not labels:
        labels = [FORM_NAMES[c] for c in changes.get("1", "") if c in FORM_NAMES]
    relation = "、".join(labels) or "变形"
    # running、saw 等同时有独立释义，保留本词并注明与原形的关系。
    if exact and (exact["stars"] or exact["frequency"]):
        return exact, f"{base['word']} 的{relation}"
    return base, f"{query} → {base['word']}（{relation}）"


def _examples(db: sqlite3.Connection, word: str) -> tuple[Example, ...]:
    tokens = TOKEN.findall(word)
    if not tokens:
        return ()
    rows = db.execute(
        """
        SELECT e.* FROM tokens AS t JOIN examples AS e ON e.rowid=t.example_id
        WHERE t.token=? ORDER BY t.example_id
    """,
        (max(tokens, key=len),),
    )
    pattern = re.compile(r"(?<!\w)" + re.escape(word) + r"(?!\w)")
    found = {}
    for row in rows:
        en = key(row["english"])
        if pattern.search(en):
            found.setdefault(" ".join(TOKEN.findall(en)), Example(*row))
            if len(found) == 64:
                break
    ranked = sorted(found.values(), key=lambda example: abs(len(example.english.split()) - 7))
    return tuple(ranked[:2])


def _parts(db: sqlite3.Connection, word: str) -> tuple[tuple[str, str, str], ...]:
    if word in NOTES:
        return NOTES[word]
    rows = db.execute(
        """
        SELECT DISTINCT kind, part, meaning FROM parts WHERE word=?
        ORDER BY CASE kind WHEN '前缀' THEN 1 WHEN '词根' THEN 2 ELSE 3 END
    """,
        (word,),
    )
    return tuple(tuple(row) for row in rows)


def lookup(db: sqlite3.Connection, query: str, *, full: bool = False) -> Entry | None:
    row, relation = _resolve(db, query)
    if not row:
        return None
    changes = exchange(row["exchange"])
    forms = [(label, changes[code]) for code, label in FORM_NAMES.items() if code in changes]
    translations = senses(row["translation"])
    definitions = tuple(senses(row["definition"])) if full or not translations else ()
    tags = tuple(TAGS.get(tag, clean(tag).upper()) for tag in row["tags"].split())
    word = row["lookup"]
    return Entry(
        word=row["word"],
        phonetic=clean(row["phonetic"]),
        stars=min(row["stars"], 5),
        translations=translations,
        forms=forms,
        relation=relation,
        tags=tags,
        definitions=definitions,
        parts=_parts(db, word) if full else (),
        examples=_examples(db, word) if full else (),
    )


def suggestions(db: sqlite3.Connection, query: str) -> list[tuple[str, str]]:
    """单次增删改或相邻换位。只查询候选词的索引，无需遍历全库。"""
    from string import ascii_lowercase

    text = key(query)
    if not 2 <= len(text) <= 40 or not text.isascii():
        return []
    variants = set()
    for i in range(len(text) + 1):
        left, right = text[:i], text[i:]
        variants.add(left + right[1:])
        if len(right) >= 2:
            variants.add(left + right[1] + right[0] + right[2:])
        for letter in ascii_lowercase:
            variants.add(left + letter + right)
            variants.add(left + letter + right[1:])
    hits = []
    candidates = list(variants)
    for i in range(0, len(candidates), 500):
        batch = candidates[i : i + 500]
        params = ",".join("?" for _ in batch)
        hits.extend(db.execute(f"SELECT * FROM words WHERE lookup IN ({params})", batch))
    hits.sort(key=lambda r: (-r["stars"], r["frequency"] or 10**9, r["word"]))
    result = []
    for hit in hits[:3]:
        meanings = senses(hit["translation"] or hit["definition"])
        if meanings:
            result.append((hit["word"], meanings[0][1][:24]))
    return result
