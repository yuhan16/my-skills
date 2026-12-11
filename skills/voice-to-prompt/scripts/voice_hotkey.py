"""Listen for draft rewrites on the Windows desktop. Use --once for a single trial."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
from time import monotonic, sleep
import tkinter as tk

from comtypes import COMError
import uiautomation as ui

from composer import HOTKEY_ID, MODIFIERS, WM_HOTKEY, focused_composer
from project_window import ProjectWindow, Selection, claim_project, kernel32
from rewrite_draft import rewrite


user32 = ctypes.WinDLL("user32", use_last_error=True)
FOCUS_EVENTS = (0x0003, 0x8005)  # EVENT_SYSTEM_FOREGROUND, EVENT_OBJECT_FOCUS
WinEventProc = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND,
                                  wintypes.LONG, wintypes.LONG, wintypes.DWORD, wintypes.DWORD)
user32.SetWinEventHook.argtypes = (wintypes.DWORD, wintypes.DWORD, wintypes.HMODULE,
                                  WinEventProc, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD)
user32.SetWinEventHook.restype = wintypes.HANDLE
user32.UnhookWinEvent.argtypes = (wintypes.HANDLE,)


def report(message):
    print(message, flush=True)


def current_editor():
    try:
        return focused_composer()
    except (COMError, LookupError):
        return None  # A disappearing accessibility element is a normal focus change.


def same_editor(first, second):
    return second is not None and ui.ControlsAreSame(first, second)


def show_result(reason, text=None):
    report(reason)
    window = tk.Tk()
    window.title("语音提示词")
    tk.Label(window, text=reason).pack(padx=12, pady=8)
    if text is not None:
        box = tk.Text(window, width=64, height=9, wrap="word")
        box.insert("1.0", text)
        box.pack(fill="both", expand=True, padx=12)

        def copy():
            window.clipboard_clear()
            window.clipboard_append(box.get("1.0", "end-1c"))
            button.configure(text="已复制")

        button = tk.Button(window, text="复制整理稿", command=copy)
        button.pack(pady=8)
    window.protocol("WM_DELETE_WINDOW", window.withdraw)
    return window


@dataclass
class Draft:
    edit: object
    text: str
    started: float
    chat: Selection
    stale: bool = False

    def matches(self, current, chat):
        return (not self.stale and self.chat == chat and same_editor(self.edit, current)
                and self.edit.GetValuePattern().Value == self.text)


def run(once, project, notify):
    registered = False
    retry_after = 0
    refresh = True
    pending = None
    hooks = []
    message = wintypes.MSG()
    popup = None
    finishing = False
    stop = Event()
    other_project = None
    changed_at = 0
    owner = ProjectWindow(project)

    @WinEventProc
    def focus_changed(*args):
        nonlocal refresh
        refresh = True

    try:
        for event in FOCUS_EVENTS:
            hook = user32.SetWinEventHook(event, event, None, focus_changed, 0, 0, 0)
            if not hook:
                raise ctypes.WinError(ctypes.get_last_error())
            hooks.append(hook)
        notify(f"已启用 {owner.label} 的 Ctrl+Alt+J。模型 gpt-6.2-sol，推理强度 low。")
        with ExitStack() as resources:
            worker = resources.enter_context(ThreadPoolExecutor(max_workers=1))
            resources.callback(stop.set)
            next_check = 0
            while True:
                if popup is not None:
                    popup.update()
                    if popup.state() == "withdrawn":
                        popup.destroy()
                        popup = None
                pressed = False
                while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
                    if message.message == WM_HOTKEY and message.wParam == HOTKEY_ID:
                        pressed = True
                    else:
                        user32.TranslateMessage(ctypes.byref(message))
                        user32.DispatchMessageW(ctypes.byref(message))

                now = monotonic()
                if refresh or pressed or now >= next_check:
                    refresh = False
                    next_check = now + 0.25  # Also catch changes within Electron's editor.
                    if not owner.alive():
                        report("Codex 窗口已关闭，监听结束。")
                        return 0
                    try:
                        active = owner.read()
                        different = active.folder if active and not owner.in_project(active) else None
                    except (COMError, LookupError):
                        active, different = None, None
                    if different != other_project:
                        other_project, changed_at = different, now
                    if different and now - changed_at >= 0.35:
                        report("已切换项目，监听结束。")
                        return 0
                    edit = current_editor() if active and not different and active.window == ui.GetForegroundWindow() else None
                    if pending is not None and not draft.stale:
                        try:
                            draft.stale = not draft.matches(edit, active)
                        except (COMError, LookupError):
                            draft.stale = True
                    if edit is None and registered:
                        user32.UnregisterHotKey(None, HOTKEY_ID)
                        registered = False
                    elif edit is not None and not registered and not finishing and now >= retry_after:
                        registered = bool(user32.RegisterHotKey(None, HOTKEY_ID, MODIFIERS, ord("J")))
                        if not registered:
                            report("Ctrl+Alt+J 注册失败，请关闭使用同一热键的实例或程序。")
                            retry_after = now + 10
                    if pressed and registered and edit is not None and pending is None:
                        try:
                            value = edit.GetValuePattern()
                            original = value.Value if value and not value.IsReadOnly else ""
                        except (COMError, LookupError):
                            original = ""
                        if original and original.strip():
                            draft = Draft(edit, original, monotonic(), active)
                            pending = worker.submit(rewrite, original, stop)
                            report(f"正在整理 {len(original)} 个字符…")

                if pending is not None and pending.done() and not other_project:
                    try:
                        output = pending.result()
                    except Exception as exc:
                        if once:
                            report(f"整理失败，原稿仍在。{exc}")
                            return 1
                        if popup is not None:
                            popup.destroy()
                        popup = show_result(f"整理失败，原稿仍在。{exc}")
                    else:
                        reason = "焦点或草稿已改变，你可以复制整理稿。"
                        try:
                            if owner.alive() and draft.matches(current_editor(), owner.read()):
                                value = draft.edit.GetValuePattern()
                                value.SetValue(output)
                                if value.Value.replace("\r\n", "\n") == output.replace("\r\n", "\n"):
                                    reason = ""
                                else:
                                    reason = "回读内容有差异，你可以复制完整整理稿。"
                        except (COMError, LookupError):
                            reason = "无法确认回填，你可以复制整理稿。"
                        elapsed = monotonic() - draft.started
                        report(f"{'已整理' if reason else '已回填并核对'}，共 {elapsed:.1f} 秒。")
                        if reason:
                            if registered:
                                user32.UnregisterHotKey(None, HOTKEY_ID)
                                registered = False
                            if popup is not None:
                                popup.destroy()
                            popup = show_result(reason, output)
                        if once:
                            if popup is not None:
                                # Continue checking for project/window exit until the user closes the result.
                                finishing = True
                            else:
                                return 0
                    pending = None
                if finishing and popup is None:
                    return 0
                # Wake on input/WinEvents without polling the keyboard.
                user32.MsgWaitForMultipleObjects(0, None, False, 80, 0x04FF)
    finally:
        if popup is not None:
            popup.destroy()
        if registered:
            user32.UnregisterHotKey(None, HOTKEY_ID)
        for hook in hooks:
            user32.UnhookWinEvent(hook)


def enable(project):
    with tempfile.TemporaryDirectory(prefix="voice-hotkey-start-") as directory:
        ready = Path(directory) / "ready"
        child = subprocess.Popen(
            [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()),
             "--project", str(project), "--ready-file", str(ready)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        deadline = monotonic() + 20
        while monotonic() < deadline:
            status = child.poll()
            if ready.exists():
                message = ready.read_text(encoding="utf-8")
                report(message)
                return 1 if message.startswith("启用失败") else 0
            if status is not None:
                raise RuntimeError(f"监听进程启动失败（{status}）。")
            sleep(0.1)
        child.terminate()
        child.wait()
        raise RuntimeError("等待监听进程启动超时。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="收到一次整理结果后退出")
    parser.add_argument("--enable", action="store_true", help="在后台为项目启用连续监听")
    parser.add_argument("--project", type=Path, default=Path.cwd(), help="项目根目录")
    parser.add_argument("--ready-file", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    project = args.project.resolve()
    if args.enable:
        return enable(project)

    def notify(message):
        if args.ready_file:
            tmp = args.ready_file.with_suffix(".tmp")
            tmp.write_text(message, encoding="utf-8")
            tmp.replace(args.ready_file)
        report(message)

    lock = claim_project(project)
    if lock is None:
        notify(f"{project.name} 已启用，无需重复启动。")
        return 0
    try:
        return run(args.once, project, notify)
    except (RuntimeError, OSError, COMError) as exc:
        if args.ready_file and args.ready_file.parent.exists():
            notify(f"启用失败：{exc}")
        else:
            report(str(exc))
        return 1
    finally:
        kernel32.CloseHandle(lock)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        pass
