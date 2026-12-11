# Skill 开发约定

每个 skill 在 `skills/` 下使用独立目录，并在根目录的 [README.md](README.md) 中登记名称和用途。每个 skill 自带运行所需的脚本、依赖声明以及独立使用说明。仓库根目录的 `.venv` 用于整库开发和测试。以下 PowerShell 命令均在项目根目录执行，使用时替换尖括号中的占位符。

- 首次创建环境：`uv venv .venv`。
- 运行 Python 脚本：`.\.venv\Scripts\python.exe .\skills\<skill>\scripts\<script>.py`。
- 在对应 skill 内维护 Python 依赖（`requirements.txt` 或 `pyproject.toml`）；根目录的 `requirements.txt` 汇总各 skill 的声明。同步测试环境：`uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt`。
- 脚本需要启动另一个 Python 进程时，使用 `sys.executable` 继承当前解释器。

在本仓库说“开启语音整理”时，按 [skills/voice-to-prompt/SKILL.md](skills/voice-to-prompt/SKILL.md) 中的 Windows 项目快捷键说明启动。
说“开启悬浮润色”时，按同一 skill 的 Windows 悬浮润色按钮说明启动。
