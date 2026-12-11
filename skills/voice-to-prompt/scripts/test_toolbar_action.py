"""Local, one-shot Codex toolbar action. Keep the draft and prepend a test marker."""

import sys
from pathlib import Path

from comtypes import COMError
import uiautomation as ui

from project_window import ProjectWindow, matching_nodes


PREFIX = "【顶栏回填测试成功】"


def visible_composer(window):
    editors = []
    for edit in matching_nodes(window, 30012, "ProseMirror"):
        if edit.ControlTypeName != "EditControl" or edit.IsOffscreen or not edit.IsEnabled:
            continue
        parent = edit.GetParentControl()
        if parent and any(c.startswith("ComposerLayoutBody") for c in parent.ClassName.split()):
            editors.append(edit)
    if len(editors) != 1:
        raise RuntimeError("请在 Codex 中只显示一个聊天输入框，再点「润色草稿」。")
    return editors[0]


def run():
    project = ProjectWindow(Path.cwd())
    if ui.GetForegroundWindow() != project.hwnd:
        raise RuntimeError("请回到当前项目的 Codex 窗口，再运行此动作。")
    edit = visible_composer(project.owner)
    value = edit.GetValuePattern()
    if not value or value.IsReadOnly:
        raise RuntimeError("当前草稿框不支持回填。")
    original = value.Value or ""
    if not original.strip():
        return "草稿为空。请先输入一段测试文字，再点「润色草稿」。"
    if original.startswith(PREFIX):
        return "当前草稿已经带有测试标记。"
    if (ui.GetForegroundWindow() != project.hwnd or project.read() != project.active
            or not ui.ControlsAreSame(edit, visible_composer(project.owner)) or value.Value != original):
        raise RuntimeError("窗口、聊天或草稿已变化，请在目标聊天里重试。")
    replacement = PREFIX + original
    value.SetValue(replacement)
    if value.Value != replacement:
        raise RuntimeError("回填后的文字与预期不一致，请检查输入框。")
    return f"已读取 {len(original)} 个字符并核对回填成功。请在输入框中检查。"


if __name__ == "__main__":
    try:
        print(run())
    except (COMError, LookupError, OSError, RuntimeError) as exc:
        print(f"顶栏测试未完成：{exc}", file=sys.stderr)
        sys.exit(1)
