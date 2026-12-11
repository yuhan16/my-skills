# my-skills

个人 Agent Skills 库。每个 skill 的说明和配套脚本放在 `skills/<名称>/` 下，共用仓库根目录的 `.venv`。开发和运行命令见 [AGENTS.md](AGENTS.md)。

## Skill 索引

| Skill | 用途 |
| --- | --- |
| [academic-literature-search](skills/academic-literature-search/SKILL.md) | 从 arXiv、Semantic Scholar 等来源检索论文，去重并排序，可将分析保存为 Obsidian 笔记。 |
| [voice-to-prompt](skills/voice-to-prompt/SKILL.md) | 把口述草稿整理成可直接发给 AI 的提示词。在 Windows Codex 中可通过悬浮按钮或 Ctrl+Alt+J 回填到草稿框。 |

## 在新检出中启用

在 Windows PowerShell 中进入仓库根目录，创建共享环境并安装依赖：

```powershell
uv venv --python 3.13 .venv
uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt
```

Codex 通过 `.agents/skills/` 下的本地目录联接读取源码。新检出中可运行以下命令为各个 skill 创建入口：

```powershell
New-Item -ItemType Directory -Path .agents\skills -Force | Out-Null
Get-ChildItem -Directory .\skills | ForEach-Object {
    $link = Join-Path .agents\skills $_.Name
    if (-not (Test-Path -LiteralPath $link)) {
        New-Item -ItemType Junction -Path $link -Target $_.FullName | Out-Null
    }
}
```
