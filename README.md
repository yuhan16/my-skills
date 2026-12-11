# my-skills

个人 Agent Skills 集合。每个 skill 都可以单独安装。选一个需要的，点击名称查看用途和运行说明。

## Skill 索引

| Skill | 用途 |
| --- | --- |
| [academic-literature-search](skills/academic-literature-search/SKILL.md) | 从 arXiv、Semantic Scholar 等来源检索论文，去重并排序，可将分析保存为 Obsidian 笔记。 |
| [voice-to-prompt](skills/voice-to-prompt/SKILL.md) | 把口述草稿整理成可直接发给 AI 的提示词。在 Windows Codex 中可通过悬浮按钮或 Ctrl+Alt+J 回填到草稿框。 |

## 单独安装 skill

以 Codex 为例，把选中的整个文件夹（含 `SKILL.md` 和配套文件）复制到目标项目的 `.agents/skills/` 下。安装文献检索后，应能看到 `.agents/skills/academic-literature-search/SKILL.md`。如需在自己的多个项目中使用，也可以复制到用户目录的 `~/.agents/skills/` 下。

运行 Python 功能前，先安装 [uv](https://docs.astral.sh/uv/getting-started/installation/)。每个 skill 的 `SKILL.md` 都给出了启动命令；首次运行时，uv 会按该 skill 的依赖清单准备环境。

## 开发和测试整个仓库

先安装 [uv](https://docs.astral.sh/uv/getting-started/installation/)，在仓库根目录打开终端。下面的命令会创建共享测试环境，安装当前平台的依赖和 pytest，然后运行文献检索的离线测试。已有 `.venv` 时，从第二行开始即可。

### Windows（PowerShell）

```powershell
uv venv --python 3.13 .venv
uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt pytest
.\.venv\Scripts\python.exe -m pytest -q skills/academic-literature-search/scripts/tests
```

要测试 `voice-to-prompt` 的桌面回填，请在 Windows 上打开 Codex，按 [语音整理和悬浮润色说明](skills/voice-to-prompt/SKILL.md) 启动对应功能。

### macOS 和 Linux（终端）

macOS 的 zsh 和 Linux 的 bash 都可以运行以下命令。两个平台均可测试文献检索；语音工具的快捷键和悬浮按钮需要 Windows 桌面。

```sh
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r requirements.txt pytest
.venv/bin/python -m pytest -q skills/academic-literature-search/scripts/tests
```

### 在 Codex 中试用正在修改的 skill

在仓库根目录运行对应命令，让 Codex 读取 `skills/` 下的源码。编辑已有 skill 后，链接仍然指向同一份文件；新增 skill 后再运行一次即可。

**Windows（PowerShell）**

```powershell
New-Item -ItemType Directory -Path .agents\skills -Force | Out-Null
Get-ChildItem -Directory .\skills | ForEach-Object {
    $link = Join-Path .agents\skills $_.Name
    if (-not (Test-Path -LiteralPath $link)) {
        New-Item -ItemType Junction -Path $link -Target $_.FullName | Out-Null
    }
}
```

**macOS 和 Linux（终端）**

```sh
mkdir -p .agents/skills
for skill in skills/*; do
    [ -f "$skill/SKILL.md" ] || continue
    name=$(basename "$skill")
    link=".agents/skills/$name"
    if [ ! -e "$link" ] && [ ! -L "$link" ]; then
        ln -s "../../$skill" "$link"
    fi
done
```
