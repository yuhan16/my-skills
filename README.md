# my-skills

个人 Agent Skills 库。每个 skill 的说明和配套脚本放在 `skills/<名称>/` 下，共用仓库根目录的 `.venv`。开发和运行命令见 [AGENTS.md](AGENTS.md)。

## Skill 索引

| Skill | 用途 |
| --- | --- |
| [voice-to-prompt](skills/voice-to-prompt/SKILL.md) | 把口述草稿整理成可直接发给 AI 的提示词。在 Windows Codex 中可通过悬浮按钮或 Ctrl+Alt+J 回填到草稿框。 |

## 在新检出中启用

在 Windows PowerShell 中进入仓库根目录，创建共享环境并安装依赖：

```powershell
uv venv --python 3.13 .venv
uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt
```

Codex 通过 `.agents/skills/` 下的本地目录联接读取源码。新检出中可运行以下命令为 `voice-to-prompt` 创建入口：

```powershell
New-Item -ItemType Directory -Path .agents\skills -Force | Out-Null
New-Item -ItemType Junction -Path .agents\skills\voice-to-prompt -Target (Resolve-Path .\skills\voice-to-prompt).Path
```
