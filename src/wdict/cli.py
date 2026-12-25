"""命令行入口。普通查词不导入网络和建库模块。"""

import argparse
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from . import dictionary
from .english import clean


def data_dir() -> Path:
    if custom := os.environ.get("WDICT_DATA_DIR"):
        return Path(custom).expanduser()
    base = os.environ.get("XDG_DATA_HOME") or "~/.local/share"
    return Path(base).expanduser() / "wdict"


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="wdict",
        description="英汉离线词典，首次查词时自动安装英汉词库。",
        usage="wdict [选项] 单词或短语 | install en-zh | update en-zh | list | import CSV",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""示例
  wdict research                    查看简明释义和完整词形
  wdict research --fmt full         查看英文释义、构词和双语例句
  wdict "machine learning"          查询短语
  wdict install en-zh               手动安装，已有词库时跳过
  wdict update en-zh                重新下载并重建英汉词库
  wdict list                        查看词库和路径
  wdict -- list                     查询英文单词 list
  wdict import ./ecdict.csv         从本地 CSV 安装或替换词库

设置 WDICT_DATA_DIR 可以指定词库目录。""",
    )
    p.add_argument("words", nargs="*", metavar="WORD", help="英文单词、短语或词库命令")
    p.add_argument("-f", "--fmt", choices=("simple", "full"), default="simple", help="显示格式")
    p.add_argument("--credits", action="store_true", help="同时显示例句署名，启用 full")
    p.add_argument("--offline", action="store_true", help="禁止下载，缺少本地词库时直接报错")
    p.add_argument("--roots", type=Path, help="随 import 导入 wordroot.txt")
    p.add_argument("--examples", type=Path, help="随 import 导入 cmn-eng.zip")
    p.add_argument("-V", "--version", action="store_true", help="显示版本号")
    return p


def _install(path: Path, errors, *, first=False, **sources) -> None:
    import csv
    from http.client import HTTPException
    from zipfile import BadZipFile

    from .installer import install

    if first:
        errors.print("首次查词，正在安装英汉词库…")
    elif not sources:
        errors.print("正在安装英汉词库…")
    try:
        stats = install(path, errors, **sources)
    except (OSError, HTTPException, csv.Error, BadZipFile, ValueError) as exc:
        raise ValueError(
            f"安装失败。{exc}\n可重试或使用 wdict import ./ecdict.csv 离线导入。"
        ) from exc
    errors.print(
        f"✓ 已安装 en-zh  {stats['words']:,} 条词目 · {stats['examples']:,} 对例句", style="green"
    )


def _run(args, p, literal: bool) -> int:
    from rich.console import Console

    out = Console(highlight=False, markup=False)
    errors = Console(stderr=True, highlight=False, markup=False)
    path = data_dir() / "en-zh.db"
    words = args.words
    command = "" if literal else words[0]
    if command == "import" and len(words) > 1:
        if len(words) != 2:
            p.error("用法为 wdict import CSV [--examples ZIP] [--roots TXT]")
        _install(path, errors, csv_path=Path(words[1]), roots=args.roots, examples=args.examples)
        return 0
    if args.roots or args.examples:
        p.error("--roots 和 --examples 仅用于 wdict import CSV")
    if command == "list" and len(words) == 1:
        if not path.is_file():
            out.print("尚未安装词库，可运行 wdict install en-zh")
        else:
            with closing(dictionary.connect(path)) as db:
                stats = dict(db.execute("SELECT name, value FROM metadata"))
            out.print(
                f"en-zh  {int(stats['words']):,} 条词目 · {int(stats['examples']):,} 对例句"
                f" · {int(stats['roots']):,} 条构词索引"
            )
            out.print(str(path), soft_wrap=True)
        return 0
    if command in ("install", "update") and len(words) > 1:
        if words[1:] != ["en-zh"]:
            p.error("目前仅支持 en-zh 英汉词库")
        if command == "install" and path.is_file():
            errors.print("en-zh 已安装。如需重新安装，请运行 wdict update en-zh。")
            return 0
        if args.offline:
            p.error("--offline 已禁止下载，可使用 wdict import ./ecdict.csv")
        _install(path, errors)
        return 0

    query = clean(" ".join(words))
    if not query:
        p.error("请输入英文单词或短语")
    if not path.is_file():
        if args.offline:
            errors.print(
                "尚未安装英汉词库，请运行 wdict install en-zh 或 wdict import ./ecdict.csv"
            )
            return 2
        _install(path, errors, first=True)
    full = args.fmt == "full" or args.credits
    with closing(dictionary.connect(path)) as db:
        entry = dictionary.lookup(db, query, full=full)
        if not entry:
            errors.print(f"未找到单词或短语「{query}」", style="yellow")
            suggestions = dictionary.suggestions(db, query)
            if suggestions:
                errors.print("你可能想查")
                for word, meaning in suggestions:
                    errors.print(f"  {word}  {meaning}")
            return 1
    from .render import render

    if out.is_terminal:
        render(out, entry, full=full, credits=args.credits)
    else:
        with out.capture() as buffer:
            render(out, entry, full=full, credits=args.credits)
        print("\n".join(line.rstrip() for line in buffer.get().splitlines()))
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    p = parser()
    args = p.parse_args(argv)
    if args.version:
        from importlib.metadata import version

        print("wdict", version("wdict"))
        return 0
    if not args.words:
        p.print_help()
        return 0
    try:
        return _run(args, p, "--" in argv)
    except KeyboardInterrupt:
        print("已取消。", file=sys.stderr)
        return 130
    except BrokenPipeError:
        return 0
    except sqlite3.DatabaseError as exc:
        print(f"词库不可用。{exc}\n可用 wdict update en-zh 重新安装。", file=sys.stderr)
    except (OSError, ValueError) as exc:
        print(f"wdict: {exc}", file=sys.stderr)
    return 2
