"""Windows accessibility and hotkey identifiers shared by the two launchers."""

import uiautomation as ui


HOTKEY_ID = 1
WM_HOTKEY = 0x0312
MODIFIERS = 0x0002 | 0x0001 | 0x4000  # Ctrl + Alt, suppress key repeat


def focused_composer():
    window = ui.GetForegroundControl()
    if window is None:
        return None
    edit = ui.GetFocusedControl()
    if not edit or edit.ControlTypeName != "EditControl" or "ProseMirror" not in edit.ClassName.split():
        return None
    parent = edit.GetParentControl()
    if not parent or not any(c.startswith("ComposerLayoutBody") for c in parent.ClassName.split()):
        return None
    top = edit.GetTopLevelControl()
    if not top or top.NativeWindowHandle != window.NativeWindowHandle or not edit.HasKeyboardFocus:
        return None
    pid = window.ProcessId
    if any(p.pid == pid and p.exeName.lower() in {"chatgpt.exe", "codex.exe"}
           for p in ui.GetProcesses(detailedInfo=False)):
        return edit
    return None
