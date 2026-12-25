"""终端排版。外部词条一律按文字输出，保留 [计] 等方括号标注。"""

import re
from collections.abc import Sequence

from rich.cells import cell_len
from rich.console import Console
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

from .english import Entry

# 采用扩展色板，避免终端将 bright_black 映射成接近背景的深灰色。
LABEL = "light_sky_blue1"
MUTED = "grey78"


def _section(console: Console, title: str) -> None:
    console.print()
    console.print(
        Rule(Text(title, style="bold"), align="left", style="dim bright_black"),
        width=min(console.width, 56),
    )


def _definitions(console: Console, rows: Sequence[tuple[str, str]]) -> None:
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold magenta", no_wrap=True)
    grid.add_column()
    for label, meaning in rows:
        grid.add_row(Text("  " + label), Text(meaning))
    console.print(grid)


def _forms(console: Console, forms: list[tuple[str, str]]) -> None:
    # 两组标签和拼写都放得下时才并排显示，长单词也能完整保留。
    width = 10 + sum(
        max(cell_len(label) for label, _ in column) + max(cell_len(form) for _, form in column)
        for column in (forms[::2], forms[1::2])
        if column
    )
    columns = 2 if console.width >= width else 1
    grid = Table.grid(padding=(0, 2))
    for _ in range(columns):
        grid.add_column(style=LABEL, no_wrap=True)
        grid.add_column()
    for i in range(0, len(forms), columns):
        row = []
        for label, form in forms[i : i + columns]:
            row.extend((Text(f"  {label}"), Text(form)))
        grid.add_row(*row)
    console.print(grid)


def _parts(console: Console, entry: Entry) -> None:
    _section(console, "词根与词缀")
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style=LABEL, no_wrap=True)
    grid.add_column(style="bold cyan")
    grid.add_column()
    for label, part, meaning in entry.parts:
        if label != "派生":
            grid.add_row(Text(f"  {label}"), Text(part), Text(meaning))
    console.print(grid)
    for label, part, meaning in entry.parts:
        if label == "派生":
            line = Text.assemble(("  派生  ", LABEL), part, (" → ", MUTED), meaning)
            line.highlight_regex(r"-\w+", style="bold cyan")
            console.print(line)


def _examples(console: Console, entry: Entry, credits: bool) -> None:
    _section(console, "双语例句")
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style=MUTED, no_wrap=True)
    grid.add_column()
    for i, example in enumerate(entry.examples, 1):
        sentence = Text(example.english)
        sentence.highlight_regex(r"(?i)(?<!\w)" + re.escape(entry.word) + r"(?!\w)", "bold cyan")
        grid.add_row(f"  {i}.", sentence)
        grid.add_row("", Text(example.chinese, style=MUTED))
        if credits:
            grid.add_row("", Text(example.credit, style=MUTED))
    console.print(grid)
    source = "  Tatoeba · ManyThings.org/anki · CC BY 2.0"
    console.print(Text(source + ("" if credits else " · 署名见 --credits"), style=MUTED))


def render(console: Console, entry: Entry, *, full: bool, credits: bool = False) -> None:
    if entry.relation:
        console.print(Text(entry.relation, style=MUTED))
    title = Text.assemble((entry.word, "bold cyan"))
    if entry.phonetic:
        phonetic = (
            entry.phonetic.strip("/").replace("ә:", "ɜː").translate(str.maketrans("'ә:", "ˈəː"))
        )
        title.append(f"  /{phonetic}/", style="default")
    if entry.stars:
        title.append("  " + "★" * entry.stars, style="yellow")
    console.print(title)
    if full and entry.tags:
        console.print(Text("  " + " · ".join(entry.tags), style=MUTED))

    if entry.translations:
        rows = entry.translations
        if not full:
            basic = [row for row in rows if row[0]]
            rows = (basic or rows)[:4]
        _definitions(console, rows)
    elif entry.definitions:
        _definitions(console, entry.definitions if full else entry.definitions[:2])

    forms = entry.forms
    if not full:
        # 动词的第三人称单数和名词复数拼写相同时，简版只列一次。
        third = dict(forms).get("第三人称单数")
        forms = [pair for pair in forms if pair != ("复数", third)]
    if forms:
        if full:
            _section(console, "词形变化")
        _forms(console, forms)
    if full:
        if entry.parts:
            _parts(console, entry)
        if entry.definitions and entry.translations:
            _section(console, "英文释义")
            _definitions(console, entry.definitions)
        if entry.examples:
            _examples(console, entry, credits)
