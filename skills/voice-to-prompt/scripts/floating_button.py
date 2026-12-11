"""Cross-project Windows split buttons for visible Codex chat composers."""

import argparse
import ctypes
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import sys
from threading import Event
from time import monotonic

from comtypes import COMError
import pywintypes
import win32api
import win32con as wc
import win32event
import win32gui as gui
import win32process

from button_window import ButtonWindows, CLASS, CONTROL_TITLE, DETAILS, EXIT, HEIGHT, UNDO, WIDTH
from desktop_session import DesktopSession
from project_window import codex_windows, matching_nodes, selection
from rewrite_draft import DEFAULT_MODEL, MODELS, rewrite
from voice_hotkey import show_result


UNAVAILABLE = (COMError, LookupError, OSError, pywintypes.error)


def composers(host):
    result = {}
    for edit in matching_nodes(host, 30012, "ProseMirror"):
        if edit.ControlTypeName != "EditControl" or edit.IsOffscreen:
            continue
        parent = edit.GetParentControl()
        if not parent or not any(c.startswith("ComposerLayoutBody") for c in parent.ClassName.split()):
            continue
        frame = parent.BoundingRectangle
        if frame.right > frame.left and frame.bottom > frame.top:
            result[tuple(edit.GetRuntimeId())] = (edit, frame)
    return result


def origin(host, editor_id, editors):
    chat = selection(host)
    # A single pane can be remounted when the user returns to a chat.
    # Split panes additionally need their own editor identity.
    return (host.NativeWindowHandle, chat, editor_id if len(editors) != 1 or not chat else None)


def equal_text(a, b):
    return a.replace("\r\n", "\n") == b.replace("\r\n", "\n")


@dataclass
class Draft:
    origin: tuple
    original: str
    output: str = ""


@dataclass
class Job:
    draft: Draft
    stop: Event
    future: object
    changed: bool = False

    def cancel(self):
        self.stop.set()
        self.future.cancel()


@dataclass
class Readback:
    draft: Draft
    undo: bool
    deadline: float


@dataclass
class Pane:
    hwnd: int
    host: object
    editor_id: tuple
    job: Job | None = None
    readback: Readback | None = None
    last_seen: float = 0

    def target(self):
        editors = composers(self.host)
        entry = editors.get(self.editor_id)
        if entry:
            return entry[0], origin(self.host, self.editor_id, editors)
        return None, None


class FloatingButtons:
    def __init__(self):
        self.panes = {}
        self.hosts = {}
        self.model = DEFAULT_MODEL
        self.history = OrderedDict()
        self.details = OrderedDict()
        self.popup = None
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.running = True
        self.suspended = False
        self.desktop = DesktopSession()
        self.windows = ButtonWindows(self.action, self.lifecycle)

    def lifecycle(self, event):
        if event == "exit":
            self.running = False
        else:
            self.suspended = event == "suspend"
            self.hosts.clear()
        for pane in self.panes.values():
            if pane.job:
                pane.job.cancel()
                pane.job = None
            self.windows.hide(pane.hwnd)

    @staticmethod
    def remember(cache, key, item):
        cache[key] = item
        cache.move_to_end(key)
        if len(cache) > 32:
            cache.popitem(last=False)

    def notify(self, message, text=None):
        if self.popup:
            self.popup.destroy()
        self.popup = show_result(message, text)

    def action(self, hwnd, action):
        if action == "exit":
            self.lifecycle("exit")
            return
        if self.suspended or not self.running:
            return
        pane = next((p for p in self.panes.values() if p.hwnd == hwnd), None)
        if not pane:
            return
        try:
            if action == "menu":
                self.menu(pane)
                return
            if action == "main" and pane.job:
                pane.job.cancel()
                pane.job = None
                self.set_label(pane, "润色")
                return
            if gui.GetForegroundWindow() != pane.host.NativeWindowHandle:
                return
            edit, key = pane.target()
            if not edit or not edit.IsEnabled:
                return
            value = edit.GetValuePattern()
            if not value or value.IsReadOnly:
                return
            if not pane.readback:
                text = value.Value or ""
                if text.replace("\u200b", "").strip():
                    stop = Event()
                    pane.job = Job(Draft(key, text), stop, self.pool.submit(rewrite, text, stop, self.model))
                    self.set_label(pane, "停止")
                else:
                    win32api.MessageBeep()
        except UNAVAILABLE:
            return  # The host may be navigating while a click is in flight.

    def set_label(self, pane, label):
        rect, scale, _ = self.windows.views[pane.hwnd]
        if rect:
            self.windows.place(pane.hwnd, rect, round(scale * 96), label)

    def menu(self, pane):
        # Model selection and exit remain available while a pane is remounting.
        key = value = None
        try:
            edit, key = pane.target()
            if edit:
                value = edit.GetValuePattern()
        except UNAVAILABLE:
            pass
        draft = self.history.get(key)
        can_undo = bool(value and draft and not pane.job and not pane.readback and equal_text(value.Value, draft.output))
        command = self.windows.menu(pane.hwnd, self.model, can_undo, key in self.details)
        if 1 <= command <= len(MODELS):
            self.model = list(MODELS)[command-1]
        elif command == EXIT:
            self.lifecycle("exit")
        elif command == DETAILS and key in self.details:
            self.notify(*self.details[key])
        elif command == UNDO and can_undo:
            edit, current = pane.target()
            if edit and current == key:
                value = edit.GetValuePattern()
                if equal_text(value.Value, draft.output):
                    self.write(pane, value, draft, undo=True)

    def write(self, pane, value, draft, undo=False):
        value.SetValue(draft.original if undo else draft.output, waitTime=0)
        pane.readback = Readback(draft, undo, monotonic() + 1.5)

    def advance(self, pane, edit, key):
        pending = pane.readback
        if pending:
            draft = pending.draft
            expect = draft.original if pending.undo else draft.output
            if edit and key == draft.origin and equal_text(edit.GetValuePattern().Value, expect):
                if pending.undo:
                    self.history.pop(key, None)
                else:
                    self.remember(self.history, key, draft)
                self.details.pop(key, None)
            elif monotonic() < pending.deadline:
                return
            else:
                self.remember(self.details, draft.origin, ("未能核对回填，请检查原输入框。", expect))
            pane.readback = None
            return
        job = pane.job
        if not job:
            return
        draft = job.draft
        value = edit.GetValuePattern() if edit and key == draft.origin else None
        if not value or value.Value != draft.original:
            job.changed = True
        if not job.future.done():
            return
        pane.job = None
        self.set_label(pane, "润色")
        try:
            draft.output = job.future.result()
        except Exception as exc:
            self.remember(self.details, draft.origin, (f"润色失败，原稿仍在。{exc}", None))
            if edit and key == draft.origin and gui.GetForegroundWindow() == pane.host.NativeWindowHandle:
                self.notify(*self.details[key])
            return
        if (not job.changed and value and value.Value == draft.original
                and self.running and not self.suspended and not job.stop.is_set()):
            try:
                self.write(pane, value, draft)
                return
            except UNAVAILABLE:
                pass
        self.remember(self.details, draft.origin, ("聊天或草稿已变化，可复制这次整理结果。", draft.output))

    def scan(self, now):
        foreground = gui.GetForegroundWindow()
        seen = set()
        for handle, host in self.hosts.items():
            working = any(p.host.NativeWindowHandle == handle and (p.job or p.readback)
                          for p in self.panes.values())
            if gui.IsIconic(handle) or (handle != foreground and not working):
                continue
            try:
                entries = composers(host)
                bounds = host.BoundingRectangle
                dpi = ctypes.windll.user32.GetDpiForWindow(handle) or 96
                s = dpi / 96
                width, height = round(WIDTH*s), round(HEIGHT*s)
                for editor_id, (edit, frame) in entries.items():
                    identity = (handle, editor_id)
                    pane = self.panes.get(identity)
                    if not pane:
                        if handle != foreground:
                            continue
                        pane = self.panes[identity] = Pane(self.windows.create(), host, editor_id)
                    seen.add(identity)
                    pane.last_seen = now
                    if pane.job or pane.readback:
                        self.advance(pane, edit, origin(host, editor_id, entries))
                    if handle == foreground:
                        x = max(bounds.left, min(frame.right, bounds.right) - width - round(8*s))
                        y = max(bounds.top, frame.top - height - round(4*s))
                        self.windows.place(pane.hwnd, (x, y, width, height), dpi, "停止" if pane.job else "润色")
                    else:
                        self.windows.hide(pane.hwnd)
            except UNAVAILABLE:
                pass
        for identity, pane in list(self.panes.items()):
            if identity in seen:
                continue
            if identity[0] != foreground or now - pane.last_seen > .5:
                self.windows.hide(pane.hwnd)
            if pane.job or pane.readback:
                if gui.IsWindow(identity[0]) and (gui.IsIconic(identity[0]) or not gui.IsWindowVisible(identity[0])):
                    continue  # Revalidate the target after it returns from the tray.
                self.advance(pane, None, None)
            elif now - pane.last_seen > 1:
                self.windows.remove(pane.hwnd)
                del self.panes[identity]

    def run(self):
        next_hosts = 0
        attach_deadline = monotonic() + 8
        try:
            while self.running:
                if gui.PumpWaitingMessages() or not self.running:
                    break
                now = monotonic()
                if self.suspended:
                    win32event.MsgWaitForMultipleObjects([], False, 1000, wc.QS_ALLINPUT)
                    continue
                if now >= next_hosts:
                    next_hosts = now + 1
                    try:
                        self.hosts = {w.NativeWindowHandle: w for w in codex_windows()}
                    except UNAVAILABLE:
                        pass  # A temporarily unavailable desktop cannot confirm window closure.
                    if not self.desktop.refresh(self.hosts.values()):
                        break
                    if not self.desktop.attached and now >= attach_deadline:
                        raise RuntimeError("未能连接 Codex 桌面进程，请打开聊天窗口并重新启用。")
                self.scan(now)
                if self.popup:
                    self.popup.update()
                    if self.popup.state() == "withdrawn":
                        self.popup.destroy()
                        self.popup = None
                interval = 200 if self.hosts or self.popup else 1000
                win32event.MsgWaitForMultipleObjects([], False, interval, wc.QS_ALLINPUT)
        finally:
            for pane in self.panes.values():
                if pane.job:
                    pane.job.cancel()
            self.pool.shutdown(cancel_futures=True)
            if self.popup:
                self.popup.destroy()
            self.windows.close()
            self.desktop.close()


def stop_running():
    hwnd = gui.FindWindow(CLASS, CONTROL_TITLE)
    if not hwnd:
        print("悬浮润色已关闭。")
        return
    pid = win32process.GetWindowThreadProcessId(hwnd)[1]
    handle = win32api.OpenProcess(0x00100000, False, pid)
    try:
        if gui.IsWindow(hwnd) and win32process.GetWindowThreadProcessId(hwnd)[1] == pid:
            gui.PostMessage(hwnd, wc.WM_CLOSE, 0, 0)
        if win32event.WaitForSingleObject(handle, 8000) != win32event.WAIT_OBJECT_0:
            raise RuntimeError("尚未确认后台程序退出。")
        print("悬浮润色已关闭。")
    finally:
        handle.Close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stop", action="store_true", help="退出本次桌面会话的悬浮润色")
    if parser.parse_args().stop:
        stop_running()
        return
    mutex = win32event.CreateMutex(None, False, "Local\\" + CLASS)
    try:
        if win32api.GetLastError() == 183:
            if sys.stdout:
                print("悬浮润色按钮已在运行。")
            return
        buttons = FloatingButtons()
        if sys.stdout:
            print("已启动。使用输入框右上方的润色按钮，或点击右侧下拉菜单。", flush=True)
        buttons.run()
    finally:
        mutex.Close()


if __name__ == "__main__":
    main()
