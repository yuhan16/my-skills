"""Track the lifetime of the desktop processes which own observed Codex windows."""

import pywintypes
import win32api
import win32event
import win32process


class DesktopSession:
    def __init__(self):
        self.processes = {}
        self.attached = False

    def refresh(self, windows):
        for pid, handle in list(self.processes.items()):
            if win32event.WaitForSingleObject(handle, 0) == win32event.WAIT_OBJECT_0:
                handle.Close()
                del self.processes[pid]
        if self.attached and not self.processes:
            return False
        for window in windows:
            hwnd = window.NativeWindowHandle
            pid = window.ProcessId
            if pid in self.processes:
                continue
            try:
                handle = win32api.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
            except pywintypes.error:
                continue
            try:
                if win32process.GetWindowThreadProcessId(hwnd)[1] == pid:
                    self.processes[pid] = handle
                    self.attached = True
                    continue
            except pywintypes.error:
                pass
            handle.Close()
        return True

    def close(self):
        for handle in self.processes.values():
            handle.Close()
        self.processes.clear()
