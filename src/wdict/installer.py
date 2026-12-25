"""英汉数据包的下载、本地导入和原子替换。"""

import hashlib
import os
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from zipfile import BadZipFile

from rich.console import Console
from rich.progress import BarColumn, DownloadColumn, Progress, TextColumn

from .build import build

REVISION = "39cfb9672c0906b63569e0453c2e6abfb9ab182a"
BASE = f"https://raw.githubusercontent.com/skywind3000/ECDICT/{REVISION}/"
CSV_URL = BASE + "ecdict.csv"
ROOT_URL = BASE + "wordroot.txt"
PAIR_URL = "https://www.manythings.org/anki/cmn-eng.zip"
CSV_SHA = "d1ecbdf9ee2b920afb6f430ca6b6bb9f559588cf0dff86e04bd255f9390843cc"
ROOT_SHA = "4b400dc5980e4a362fa12c7a49b326bb621c4e6bebd5f37146fbdcbe9db6bb6e"


def download(
    console: Console, label: str, url: str, path: Path, limit_mb: int, digest: str = ""
) -> Path:
    request = Request(
        url,
        headers={"User-Agent": "wdict/0.1 (offline English-Chinese dictionary)", "Accept": "*/*"},
    )
    checksum = hashlib.sha256()
    progress = Progress(
        TextColumn("{task.description}"),
        BarColumn(bar_width=22),
        DownloadColumn(),
        console=console,
        transient=True,
        disable=not console.is_interactive,
    )
    with urlopen(request, timeout=45) as response, path.open("wb") as f, progress:
        total = int(response.headers.get("Content-Length", 0))
        task = progress.add_task(f"下载{label}", total=total or None)
        while chunk := response.read(128 * 1024):
            if f.tell() + len(chunk) > limit_mb * 1024**2:
                raise ValueError(f"{label}超过大小限制")
            f.write(chunk)
            checksum.update(chunk)
            progress.advance(task, len(chunk))
        if not f.tell() or (total and f.tell() != total):
            raise ValueError(f"{label}下载不完整")
    if digest and checksum.hexdigest() != digest:
        raise ValueError(f"{label}校验失败")
    return path


def install(
    path: Path,
    console: Console,
    *,
    csv_path: Path | None = None,
    roots: Path | None = None,
    examples: Path | None = None,
) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".wdict-", dir=path.parent) as tmp:
        folder = Path(tmp)
        local = csv_path is not None
        if not local:
            csv_path = download(console, "英汉词库", CSV_URL, folder / "ecdict.csv", 100, CSV_SHA)
            try:
                roots = download(console, "词根表", ROOT_URL, folder / "wordroot.txt", 4, ROOT_SHA)
            except (OSError, HTTPException, ValueError) as exc:
                if path.exists():
                    raise
                console.print(f"词根表下载失败，继续安装主词库。{exc}", style="yellow")
            try:
                examples = download(console, "双语例句", PAIR_URL, folder / "cmn-eng.zip", 16)
            except (OSError, HTTPException, ValueError) as exc:
                if path.exists():
                    raise
                console.print(f"例句下载失败，继续安装主词库。{exc}", style="yellow")
        candidate = folder / "en-zh.db"
        with console.status("正在构建离线索引…"):
            try:
                stats = build(candidate, csv_path, roots, examples)
            except (BadZipFile, ValueError) as exc:
                # 动态更新的第三方语料可能临时失效，已校验的主词库仍可用。
                if local or not examples or path.exists():
                    raise
                console.print(f"例句包无法读取，跳过例句。{exc}", style="yellow")
                candidate = folder / "base.db"
                stats = build(candidate, csv_path, roots, None)
        os.replace(candidate, path)
    return stats
