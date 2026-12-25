# wdict

离线英汉命令行词典。Python 3.11+，Rich 排版，SQLite 本地索引。词库与程序分开安装。

## 开始使用

在项目目录执行以下命令。安装需要 [uv](https://docs.astral.sh/uv/)。

```sh
uv tool install .
wdict research
wdict research --fmt full
wdict "machine learning"
wdict researched
```

也可以在仓库内直接执行 `uv run wdict research`，或用 `pipx install .` 安装。
`preview/` 是前期设计样例，正式入口是 `wdict`。

默认输出音标、星级、基本中文释义和完整词形。窗口较窄时，词形改用单列。
`-f full` 增加独立一行的考试标签、完整释义、词根词缀、英英解释和最多两对双语例句。
缺少数据的栏目自动隐藏。用 `--credits` 查看每对例句的作者和编号。

词形优先使用 ECDICT 标注。变形词可回到原形，有独立释义的常用词保留自身词条。
拼写建议覆盖一次插入、删除、替换或相邻字母换位。用 `wdict -- list` 查询与管理命令同名的单词。

## 词库管理

首次查词会下载约 64 MiB 数据，构建约 104 MiB 的离线索引，之后查询无需联网。
下载请求不包含查询词。手动安装和本地导入示例

```sh
wdict install en-zh
wdict list
wdict --offline research
wdict update en-zh
wdict import ./ecdict.csv --roots ./wordroot.txt --examples ./cmn-eng.zip
```

- `install en-zh` 已安装时跳过。首次安装若例句或词根源暂时不可用，仍可使用主词库。
- `--offline` 在词库缺失时也禁止自动下载。
- `update en-zh` 从当前版本指定的数据源重新安装，适合重试补充下载或修复损坏的数据库。
- `import` 只读本地源文件。CSV 要求 UTF-8 和 ECDICT 表头，至少包含 `word` 与 `translation`。`--roots` 和 `--examples` 可选。
- 更新和导入成功后替换整个数据库，包括先前的自定义数据。保留原始导入文件以便重建。建库失败时旧文件不受影响。
- 默认路径为 `~/.local/share/wdict/en-zh.db`，遵循 `XDG_DATA_HOME`。可用 `WDICT_DATA_DIR` 单独指定存放数据库的目录。

重定向时输出纯文本。提示和错误写入标准错误。退出码 0 表示成功，1 表示查无此词，2 表示参数或词库错误。

## 数据来源

- [ECDICT](https://github.com/skywind3000/ECDICT/tree/39cfb9672c0906b63569e0453c2e6abfb9ab182a) 的 ecdict.csv 和 wordroot.txt 使用固定快照并校验 SHA-256，见 [MIT 许可](src/wdict/ECDICT-LICENSE.txt)。音标沿用词库记法并统一重音、长音等符号。
- 词根只关联词根表明确列出的例词。另有少量人工教学标注，见 [research 词源说明](https://www.oxfordlearnersdictionaries.com/definition/english/research_2)。词根表的释义主要为英文。
- [ManyThings](https://www.manythings.org/anki/) 整理的 [Tatoeba](https://tatoeba.org/) 英汉句对使用 [CC BY 2.0 FR](https://creativecommons.org/licenses/by/2.0/fr/) 许可。保留原始署名和简繁体。示例按整词或短语匹配，未做逐义项对齐。转载例句时请保留来源和对应署名。

## 开发与验证

```sh
uv sync
uv run pytest -q
uv run ruff check src tests
uv build
```

测试使用临时目录和小型词库，不访问网络。安装、查询、英文字段解析和终端展示分别位于
`installer.py` / `build.py`、`dictionary.py`、`english.py` 和 `render.py`。
