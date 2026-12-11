"""Identify the active project from Codex's Windows accessibility navigation."""

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path

from comtypes import COMError
import uiautomation as ui
from uiautomation.uiautomation import _AutomationClient


user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))


def claim_project(path):
    key = hashlib.sha256(os.fsencode(os.path.normcase(str(path.resolve())))).hexdigest()
    handle = kernel32.CreateMutexW(None, False, "Local\\voice-to-prompt-" + key)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(handle)
        return None
    return handle


@dataclass(frozen=True)
class Selection:
    folder: str
    group_id: tuple
    chat_id: tuple
    window: int


def matching_nodes(window, property_id, substring):
    automation = _AutomationClient.instance().IUIAutomation
    condition = automation.CreatePropertyConditionEx(property_id, substring, 2)  # MatchSubstring
    items = window.Element.FindAll(4, condition)  # TreeScope_Descendants
    return [ui.Control.CreateControlFromElement(items.GetElement(i)) for i in range(items.Length)]


def selection(window):
    """Only accept a selected chat that belongs to an actual project group."""
    try:
        selected = []
        for row in matching_nodes(window, 30102, "current=page"):
            if "sidebar-item" not in row.ClassName.split():
                continue
            node = row.GetParentControl()
            while node and not node.NativeWindowHandle:
                if "group/cwd" in node.ClassName.split():
                    selected.append(Selection(node.Name, tuple(node.GetRuntimeId()),
                                              tuple(row.GetRuntimeId()), window.NativeWindowHandle))
                    break
                node = node.GetParentControl()
        return selected[0] if len(selected) == 1 else None
    except (COMError, LookupError):
        return None  # Sidebar can disappear for a frame during navigation.


def codex_windows():
    pids = {p.pid for p in ui.GetProcesses(False) if p.exeName.lower() in {"chatgpt.exe", "codex.exe"}}
    return [w for w in ui.GetRootControl().GetChildren()
            if w.ProcessId in pids and w.ClassName == "Chrome_WidgetWin_1"]


class ProjectWindow:
    def __init__(self, project):
        windows = codex_windows()
        foreground = ui.GetForegroundWindow()
        windows.sort(key=lambda w: w.NativeWindowHandle != foreground)
        for window in windows:
            active = selection(window)
            if active and active.folder.casefold() == Path(project).name.casefold():
                groups = matching_nodes(window, 30012, "group/cwd")
                if sum(g.Name.casefold() == active.folder.casefold() for g in groups) != 1:
                    raise RuntimeError("存在同名的项目分组，请给它们设置不同的显示名称后重试。")
                self.label = active.folder
                self.owner = window
                self.hwnd = active.window
                self.pid = window.ProcessId
                self.active = active
                return
            if window.NativeWindowHandle == foreground:
                break
        raise RuntimeError("请在 Codex 打开目标项目的聊天、展开项目侧栏，然后重新启用。")

    def alive(self):
        pid = wintypes.DWORD()
        return bool(user32.GetWindowThreadProcessId(self.hwnd, ctypes.byref(pid)) and pid.value == self.pid)

    def in_project(self, active):
        if active is None or active.folder != self.label:
            return False
        if (self.active.window, self.active.group_id) != (active.window, active.group_id):
            # A remounted sidebar can assign a fresh runtime ID to the same folder.
            window = ui.ControlFromHandle(active.window)
            if window is None:
                return False
            groups = matching_nodes(window, 30012, "group/cwd")
            if sum(g.Name.casefold() == self.label.casefold() for g in groups) != 1:
                return False
            self.active = active
        return True

    def read(self):
        # The user may open a different project in a second desktop window.
        foreground = ui.GetForegroundWindow()
        if foreground and foreground != self.hwnd:
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(foreground, ctypes.byref(pid))
            if pid.value == self.pid:
                other = ui.ControlFromHandle(foreground)
                if other and other.ClassName == "Chrome_WidgetWin_1":
                    return selection(other)
        if user32.IsIconic(self.hwnd):
            return None
        return selection(self.owner)
