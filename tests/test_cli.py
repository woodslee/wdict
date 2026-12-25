import csv
import json
from io import BytesIO
from zipfile import ZipFile

import pytest

from wdict import cli, installer


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("WDICT_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.setenv("COLUMNS", "80")
    monkeypatch.setattr(installer, "urlopen", lambda *a, **kw: pytest.fail("意外联网"))


@pytest.fixture
def sources(tmp_path):
    source = tmp_path / "dict.csv"
    with source.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["word", "phonetic", "translation", "definition", "collins", "tag", "exchange"]
        )
        writer.writerows(
            [
                [
                    "research",
                    "ri'sә:tʃ",
                    r"n. 研究, 调查\nvi. 研究",
                    "n. careful study",
                    5,
                    "cet4 ky",
                    "i:researching/d:researched/3:researches/p:researched/s:researches",
                ],
                ["researched", "", "v. 过去式", "", 0, "", "0:research/1:dp"],
                ["run", "", "v. 跑", "", 5, "", "i:running/p:ran/d:run/3:runs/0:run"],
                ["running", "", "n. 跑步", "", 4, "", "0:run/1:i"],
                ["machine learning", "", "[计] 机器学习", "", 0, "", ""],
                ["biology", "", "n. 生物学", "", 0, "", ""],
                ["list", "", "n. 名单", "", 0, "", ""],
                ["dummy", "", "[bold] \x1b[31m标记", "", 0, "", ""],
            ]
        )
    roots = tmp_path / "wordroot.txt"
    roots.write_text(
        json.dumps(
            {
                "bio, bi": dict(meaning="life", example=["biology"], **{"class": "root"}),
            }
        )
    )
    pairs = tmp_path / "pairs.zip"
    with ZipFile(pairs, "w") as z:
        z.writestr(
            "cmn.txt",
            "A researcher.\t研究员。\t#1\nResearch takes time.\t研究耗时。\t#2\n"
            "Research takes time!\t研究耗时！\t#3\n",
        )
    return source, roots, pairs


@pytest.fixture
def installed(sources, capsys):
    csv_path, roots, pairs = sources
    assert cli.main(["import", str(csv_path), "--roots", str(roots), "--examples", str(pairs)]) == 0
    capsys.readouterr()
    return cli.data_dir() / "en-zh.db"


def test_first_query_then_offline(monkeypatch, sources, capsys):
    payloads = dict(zip([installer.CSV_URL, installer.ROOT_URL, installer.PAIR_URL], sources))
    calls = []

    def fake(console, label, url, path, *args):
        calls.append(url)
        return payloads[url]

    monkeypatch.setattr(installer, "download", fake)
    assert cli.main(["research"]) == 0
    first = capsys.readouterr()
    assert "首次查词" in first.err and "首次" not in first.out
    assert cli.main(["--offline", "research", "--fmt", "simple"]) == 0
    assert capsys.readouterr().out == first.out
    assert cli.main(["install", "en-zh"]) == 0
    assert len(calls) == 3


def test_offline_empty_and_help(capsys):
    assert cli.main(["--offline", "research"]) == 2
    assert "wdict install" in capsys.readouterr().err
    assert cli.main(["list"]) == 0
    assert cli.main([]) == 0
    assert not cli.data_dir().exists()


def test_simple(installed, capsys):
    assert cli.main(["RESEARCH"]) == 0
    out = capsys.readouterr().out
    assert len(out.splitlines()) == 5
    assert all(
        word in out
        for word in (
            "研究",
            "第三人称单数",
            "researches",
            "现在分词",
            "researching",
            "过去式",
            "过去分词",
            "★★★★★",
        )
    )
    assert out.count("researched") == 2
    assert all(s not in out for s in ("+es", "CET4", "英文释义", "词根", "\x1b"))


def test_full(installed, capsys):
    assert cli.main(["research", "-f", "full", "--credits"]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[1].strip() == "CET4 · 考研"
    assert all(
        t in out
        for t in (
            "careful study",
            "词根与词缀",
            "researcher（研究者）",
            "双语例句",
            "研究耗时。",
            "#2",
            "复数",
        )
    )
    assert "A researcher." not in out
    assert "#3" not in out


@pytest.mark.parametrize("fmt", ["simple", "full"])
def test_readable_labels_in_dark_terminal(installed, monkeypatch, capsys, fmt):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("FORCE_COLOR", "1")
    monkeypatch.setenv("TERM", "xterm-256color")
    assert cli.main(["research", "-f", fmt]) == 0
    out = capsys.readouterr().out
    assert "\x1b[38;5;153m  现在分词" in out
    if fmt == "full":
        assert "\x1b[38;5;153m  复数" in out
        assert "\x1b[38;5;153m  词根" in out
        assert "\x1b[38;5;251m  CET4" in out
        assert "\x1b[38;5;251m研究耗时。" in out


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["researched"], "researched → research"),
        (["ran"], "ran → run"),
        (["running"], "跑步"),
        (["machine", "learning"], "[计] 机器学习"),
        (["Machine   Learning"], "机器学习"),
        (["--", "list"], "名单"),
        (["list"], "8 条词目"),
        (["biology", "-f", "full"], "life"),
        (["dummy"], "[bold] [31m标记"),
    ],
)
def test_lookup(installed, capsys, args, expected):
    assert cli.main(args) == 0
    out = capsys.readouterr().out
    assert expected in out and "\x1b" not in out
    assert "双语例句" not in out


def test_missing_word(installed, capsys):
    assert cli.main(["reserch"]) == 1
    capture = capsys.readouterr()
    assert capture.out == "" and "research" in capture.err


@pytest.mark.parametrize("width", [32, 48, 52, 58, 80, 120])
def test_width(installed, monkeypatch, capsys, width):
    from rich.cells import cell_len

    monkeypatch.setenv("COLUMNS", str(width))
    assert cli.main(["research", "-f", "full"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert all(cell_len(line) <= width for line in lines)
    assert all("…" not in line for line in lines)


def test_bad_import_preserves_old_db(installed, sources, capsys):
    old = installed.read_bytes()
    csv_path, _roots, pairs = sources
    pairs.write_text("bad zip")
    assert cli.main(["import", str(csv_path), "--examples", str(pairs)]) == 2
    csv_path.write_text("not a csv")
    assert cli.main(["import", str(csv_path)]) == 2
    assert old == installed.read_bytes()
    assert "Traceback" not in capsys.readouterr().err


def test_checksum_failure_keeps_old_db(installed, monkeypatch, capsys):
    old = installed.read_bytes()
    response = BytesIO(b"html")
    response.headers = {}
    monkeypatch.setattr(installer, "urlopen", lambda *a, **kw: response)
    assert cli.main(["update", "en-zh"]) == 2
    assert "校验失败" in capsys.readouterr().err
    assert installed.read_bytes() == old


def test_unavailable_supplements(monkeypatch, sources, capsys):
    def fake(console, label, url, path, *args):
        if url == installer.CSV_URL:
            return sources[0]
        raise OSError("timeout")

    monkeypatch.setattr(installer, "download", fake)
    assert cli.main(["install", "en-zh"]) == 0
    assert "下载失败" in capsys.readouterr().err
    assert cli.main(["research", "-f", "full"]) == 0
    out = capsys.readouterr().out
    assert "英文释义" in out and "双语例句" not in out
    assert cli.main(["update", "en-zh"]) == 2
    assert cli.main(["--offline", "research"]) == 0
