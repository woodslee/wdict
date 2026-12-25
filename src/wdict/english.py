"""ECDICT 英语字段的解析和构词标注。"""

import re
from dataclasses import dataclass

FORM_NAMES = {
    "3": "第三人称单数",
    "p": "过去式",
    "i": "现在分词",
    "d": "过去分词",
    "s": "复数",
    "r": "比较级",
    "t": "最高级",
}
TAGS = {
    "zk": "中考",
    "gk": "高考",
    "ky": "考研",
    "cet4": "CET4",
    "cet6": "CET6",
    "ielts": "IELTS",
    "toefl": "TOEFL",
    "gre": "GRE",
}
POS = re.compile(r"^([a-z]{1,8}(?:\.[a-z]+)*\.|[nvasr])\s+(.+)$", re.IGNORECASE)
TOKEN = re.compile(r"[^\W_]+")
CONTROLS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


@dataclass(frozen=True)
class Example:
    english: str
    chinese: str
    credit: str


@dataclass(frozen=True)
class Entry:
    word: str
    phonetic: str
    stars: int
    translations: list[tuple[str, str]]
    forms: list[tuple[str, str]]
    relation: str = ""
    tags: tuple[str, ...] = ()
    definitions: tuple[tuple[str, str], ...] = ()
    parts: tuple[tuple[str, str, str], ...] = ()
    examples: tuple[Example, ...] = ()


def key(text: str) -> str:
    return " ".join(text.casefold().replace("’", "'").split())


def clean(text: str) -> str:
    return CONTROLS.sub("", text).strip()


def senses(text: str) -> list[tuple[str, str]]:
    result = []
    for raw in text.replace(r"\n", "\n").splitlines():
        line = clean(raw)
        if not line:
            continue
        if match := POS.match(line):
            result.append((match[1].rstrip(".") + ".", match[2]))
        else:
            result.append(("", line))
    return result


def exchange(text: str) -> dict[str, str]:
    result = {}
    for item in text.split("/"):
        code, _, word = item.partition(":")
        if code and word.strip():
            result[code] = clean(word)
    return result


# 只对核对过的词条补充教学拆解，不根据相似拼写推断词源。
# research 中 re- 的用法参见 https://www.oxfordlearnersdictionaries.com/definition/english/research_2
NOTES = {
    "research": (
        ("前缀", "re-", "在这里表示强调"),
        ("词根", "search", "寻找，搜寻"),
        ("派生", "research + -er", "researcher（研究者）"),
    ),
    "unbelievable": (
        ("前缀", "un-", "否定"),
        ("词基", "believe", "相信"),
        ("后缀", "-able", "能够……的"),
    ),
}


def root_rows(roots: dict):
    """只索引 wordroot.txt 显式列举的例词，并匹配该词实际使用的变体。"""
    for name, info in roots.items():
        category = info["class"]
        kind = "前缀" if category == "prefix" else "词根" if category == "root" else "后缀"
        variants = sorted(re.sub(r"\d+", "", name).split(", "), key=len, reverse=True)
        for sample in info.get("example", []):
            word = key(re.sub(r"\d+$", "", sample))
            for part in variants:
                value = part.strip("-").casefold()
                if not value:
                    continue
                if kind == "前缀" and not word.startswith(value):
                    continue
                if kind == "后缀" and not word.endswith(value):
                    continue
                if value in word and info.get("meaning"):
                    yield word, kind, clean(part), clean(info["meaning"])
                    break
