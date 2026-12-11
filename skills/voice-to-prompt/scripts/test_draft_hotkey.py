"""Windows one-shot Codex composer test. From the project root, run:

    uv pip install --python .venv/Scripts/python.exe uiautomation==2.0.29
    .venv/Scripts/python.exe skills/voice-to-prompt/scripts/test_draft_hotkey.py
"""

import ctypes
from ctypes import wintypes
from time import monotonic, sleep

import uiautomation as ui
from comtypes import COMError


from composer import HOTKEY_ID, MODIFIERS, WM_HOTKEY, focused_composer

PREFIX = "【本地回填测试成功】"


def replace_test_draft():
    edit = focused_composer()
    if edit is None:
        print("请将光标放在 Codex 对话草稿框中，再按快捷键。", flush=True)
        return False
    value = edit.GetValuePattern()
    if value is None or value.IsReadOnly:
        print("当前草稿框未提供可写的 ValuePattern。", flush=True)
        return False
    original = value.Value or ""
    if not original.strip() or original.startswith(PREFIX):
        print("请输入一段新的测试文字，再按快捷键。", flush=True)
        return False
    replacement = PREFIX + original
    current = ui.GetFocusedControl()
    if current is None or not ui.ControlsAreSame(edit, current) or value.Value != original:
        print("焦点或草稿已改变，已跳过回填。", flush=True)
        return False
    value.SetValue(replacement)
    if value.Value != replacement:
        raise RuntimeError("控件回读与测试稿不一致，请检查输入框。")
    print(f"回填并回读成功。原稿 {len(original)} 个字符，已保留在标记之后。", flush=True)
    return True


def main():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    if not user32.RegisterHotKey(None, HOTKEY_ID, MODIFIERS, ord("J")):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        print("已就绪。在 Codex 草稿框输入测试文字，按 Ctrl+Alt+J。成功后退出，最长等待 10 分钟。", flush=True)
        message = wintypes.MSG()
        deadline = monotonic() + 600
        while monotonic() < deadline:
            if user32.PeekMessageW(ctypes.byref(message), None, WM_HOTKEY, WM_HOTKEY, 1):
                if message.wParam == HOTKEY_ID and replace_test_draft():
                    return
            sleep(0.05)
        print("测试已超时，请重新启动。")
    finally:
        user32.UnregisterHotKey(None, HOTKEY_ID)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (COMError, OSError, RuntimeError) as exc:
        raise SystemExit(f"测试已停止：{exc}")
