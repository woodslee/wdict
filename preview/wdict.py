# /// script
# requires-python = ">=3.11"
# dependencies = ["rich>=14,<15"]
# ///
"""wdict 终端排版预览。仅使用样例数据，不会下载或安装词库。"""

import argparse
from time import sleep

from rich.console import Console
from rich.progress import BarColumn, Progress, TaskProgressColumn, TextColumn
from rich.rule import Rule
from rich.table import Table
from rich.text import Text


WORD = "research"
CHINESE = [
    ("n.", "研究，调查，研究成果"),
    ("v.", "研究，调查，探究"),
]
ENGLISH = [
    ("n.", "Careful study of a subject to discover new facts."),
    ("v.", "To study a subject in detail."),
]
EXAMPLES = [
    ("Her research focuses on sleep.", "她主要研究睡眠。"),
    ("We need to research the market first.", "我们需要先做市场调研。"),
]
FORMS = [
    ("第三人称单数", "researches"),
    ("过去式", "researched"),
    ("现在分词", "researching"),
    ("过去分词", "researched"),
]
# 教学拆解，按词条人工标注。re- 在此词中的用法见 Oxford Learner's Dictionaries。
# https://www.oxfordlearnersdictionaries.com/definition/english/research_2
WORD_PARTS = [
    ("前缀", "re-", "在这里表示强调"),
    ("词根", "search", "寻找，搜寻"),
]


def section(console: Console, label: str) -> None:
    console.print()
    console.print(
        Rule(Text(label, style="bold"), align="left", style="dim bright_black"),
        width=min(console.width, 56),
    )


def definitions(console: Console, entries: list[tuple[str, str]]) -> None:
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold magenta", no_wrap=True)
    grid.add_column()
    for pos, meaning in entries:
        grid.add_row(f"  {pos}", meaning)
    console.print(grid)


def examples(console: Console) -> None:
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bright_black", no_wrap=True)
    grid.add_column()
    for number, (source, translation) in enumerate(EXAMPLES, start=1):
        sentence = Text(source)
        sentence.highlight_words([WORD], "bold cyan")
        grid.add_row(f"  {number}.", sentence)
        grid.add_row("", Text(translation, style="bright_black"))
    console.print(grid)


def forms(console: Console) -> None:
    grid = Table.grid(padding=(0, 2))
    pairs = 2 if console.width >= 52 else 1
    for _ in range(pairs):
        grid.add_column(style="bright_black", no_wrap=True)
        grid.add_column()
    for i in range(0, len(FORMS), pairs):
        row = []
        for label, word in FORMS[i : i + pairs]:
            row.extend((f"  {label}", word))
        grid.add_row(*row)
    console.print(grid)


def word_parts(console: Console) -> None:
    if not WORD_PARTS:
        return
    section(console, "词根与词缀")
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bright_black", no_wrap=True)
    grid.add_column(style="bold cyan", no_wrap=True)
    grid.add_column()
    for label, part, meaning in WORD_PARTS:
        grid.add_row(f"  {label}", part, meaning)
    console.print(grid)
    derived = Table.grid(padding=(0, 2))
    derived.add_column(style="bright_black", no_wrap=True)
    derived.add_column()
    derived.add_row(
        "  派生",
        Text.assemble(
            WORD,
            (" + ", "bright_black"),
            ("-er", "bold cyan"),
            (" → ", "bright_black"),
            "researcher",
            ("（研究者）", "bright_black"),
        ),
    )
    console.print(derived)


def lookup(console: Console, fmt: str) -> None:
    title = Text.assemble(
        (WORD, "bold cyan"), "  /rɪˈsɜːtʃ/", ("  ★★★★★", "yellow")
    )
    console.print(title)
    if fmt == "full":
        console.print(Text("  CET4 · 考研 · IELTS", style="bright_black"))
    definitions(console, CHINESE)
    if fmt == "full":
        section(console, "词形变化")
    forms(console)
    if fmt == "simple":
        return
    word_parts(console)
    section(console, "英文释义")
    definitions(console, ENGLISH)
    section(console, "双语例句")
    examples(console)


def prompt(console: Console, command: str, options: str = "") -> None:
    console.print(
        Text.assemble(("❯ ", "bold green"), ("wdict ", "bold"), command, (options, "blue"))
    )


def demo(console: Console) -> None:
    prompt(console, WORD)
    lookup(console, "simple")
    console.print()
    prompt(console, WORD, " --fmt full")
    lookup(console, "full")


def install_demo(console: Console) -> None:
    """独立演示首次查词和手动安装，仅在交互终端播放进度条。"""
    for first_run in (True, False):
        if not first_run:
            console.print()
        prompt(console, WORD if first_run else "install en-zh")
        if console.is_interactive and console.file.isatty():
            with Progress(
                TextColumn("正在下载英汉词库"),
                BarColumn(bar_width=22, complete_style="cyan", finished_style="green"),
                TaskProgressColumn(),
                console=console,
                transient=True,
            ) as progress:
                for _ in progress.track(range(20)):
                    sleep(0.05)
        message = "首次查词，已自动安装英汉词库" if first_run else "已安装英汉词库"
        console.print(f"[bold green]✓[/] {message}  [bright_black]en-zh[/]")
        if first_run:
            lookup(console, "simple")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("word", nargs="?", choices=[WORD], help="省略时对比两种格式")
    parser.add_argument("-f", "--fmt", choices=["simple", "full"])
    parser.add_argument("--install-demo", action="store_true", help="模拟首次查词和手动安装")
    args = parser.parse_args()
    console = Console(highlight=False)
    if args.install_demo:
        install_demo(console)
    elif args.word or args.fmt:
        lookup(console, args.fmt or "simple")
    else:
        demo(console)


if __name__ == "__main__":
    main()
