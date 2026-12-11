"""Non-activating Win32 split button, sized in logical pixels."""

import ctypes
from ctypes import wintypes

import win32api
import win32con as wc
import win32gui as gui

from rewrite_draft import MODELS


CLASS = "VoiceToPrompt.FloatingButton"
CONTROL_TITLE = "VoiceToPrompt.SessionControl"
TEAL = win32api.RGB(27, 85, 76)
WHITE = win32api.RGB(255, 255, 255)
WIDTH, HEIGHT, DIVIDER = 108, 32, 79
UNDO, EXIT, DETAILS = 101, 102, 103
track = ctypes.windll.user32.TrackPopupMenu
track.argtypes = (wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                  ctypes.c_int, wintypes.HWND, ctypes.c_void_p)
track.restype = wintypes.UINT


class ButtonWindows:
    def __init__(self, action, lifecycle):
        self.action = action
        self.lifecycle = lifecycle
        self.control = None
        self.views = {}
        self.fonts = {}
        cls = gui.WNDCLASS()
        cls.hInstance = win32api.GetModuleHandle(None)
        cls.hCursor = gui.LoadCursor(0, wc.IDC_HAND)
        cls.lpszClassName = CLASS
        cls.lpfnWndProc = self.message
        gui.RegisterClass(cls)
        self.instance = cls.hInstance
        # This invisible top-level window survives even with zero visible editors.
        self.control = gui.CreateWindowEx(wc.WS_EX_TOOLWINDOW | wc.WS_EX_NOACTIVATE, CLASS,
                                          CONTROL_TITLE, wc.WS_POPUP, 0, 0, 0, 0, 0, 0, self.instance, None)
        register = ctypes.windll.user32.RegisterSuspendResumeNotification
        register.argtypes = (wintypes.HWND, wintypes.DWORD)
        register.restype = wintypes.HANDLE
        self.power_registration = register(self.control, 0)
        if not self.power_registration:
            gui.DestroyWindow(self.control)
            raise ctypes.WinError()

    def create(self):
        hwnd = gui.CreateWindowEx(wc.WS_EX_TOOLWINDOW | wc.WS_EX_TOPMOST | wc.WS_EX_NOACTIVATE,
                                  CLASS, "润色", wc.WS_POPUP, 0, 0, 0, 0, 0, 0, self.instance, None)
        self.views[hwnd] = (None, 1, "润色")
        return hwnd

    def place(self, hwnd, rect, dpi, label):
        old_rect, old_scale, old_label = self.views[hwnd]
        s = dpi / 96
        self.views[hwnd] = (rect, s, label)
        if label != old_label:
            gui.SetWindowText(hwnd, label)
        if rect != old_rect:
            if old_rect is None or old_scale != s:
                width, height = rect[2:]
                region = gui.CreateRoundRectRgn(0, 0, width+1, height+1, height, height)
                gui.SetWindowRgn(hwnd, region.Detach(), False)
            gui.SetWindowPos(hwnd, wc.HWND_TOPMOST, *rect, wc.SWP_NOACTIVATE | wc.SWP_SHOWWINDOW)
        if rect != old_rect or label != old_label:
            gui.InvalidateRect(hwnd, None, False)

    def hide(self, hwnd):
        rect, scale, label = self.views[hwnd]
        if rect is not None:
            gui.ShowWindow(hwnd, wc.SW_HIDE)
            self.views[hwnd] = (None, scale, label)

    def remove(self, hwnd):
        gui.DestroyWindow(hwnd)
        self.views.pop(hwnd, None)

    def close(self):
        for hwnd in list(self.views):
            self.remove(hwnd)
        for font in self.fonts.values():
            gui.DeleteObject(font)
        ctypes.windll.user32.UnregisterSuspendResumeNotification(wintypes.HANDLE(self.power_registration))
        gui.DestroyWindow(self.control)

    def message(self, hwnd, msg, wp, lp):
        if hwnd == self.control:
            if msg == wc.WM_CLOSE:
                ctypes.windll.user32.EndMenu()
                self.lifecycle("exit")
                return 0
            if msg == wc.WM_POWERBROADCAST and wp in (4, 7, 18):
                self.lifecycle("suspend" if wp == 4 else "resume")
                return 1
        if msg == wc.WM_MOUSEACTIVATE:
            return wc.MA_NOACTIVATE
        if msg == wc.WM_ERASEBKGND:
            return 1
        if msg == wc.WM_PAINT:
            dc, ps = gui.BeginPaint(hwnd)
            try:
                if hwnd in self.views:
                    self.paint(hwnd, dc)
            finally:
                gui.EndPaint(hwnd, ps)
            return 0
        if hwnd in self.views:
            if msg in (wc.WM_LBUTTONUP, wc.WM_RBUTTONUP):
                x = win32api.LOWORD(lp)
                menu = msg == wc.WM_RBUTTONUP or x >= round(DIVIDER * self.views[hwnd][1])
                self.action(hwnd, "menu" if menu else "main")
                return 0
            if msg == wc.WM_CLOSE:
                self.action(hwnd, "exit")
                return 0
        return gui.DefWindowProc(hwnd, msg, wp, lp)

    def paint(self, hwnd, dc):
        rect, s, label = self.views[hwnd]
        if not rect:
            return
        width, height = rect[2:]
        # Compose the entire frame before displaying it.
        mem = gui.CreateCompatibleDC(dc)
        bitmap = gui.CreateCompatibleBitmap(dc, width, height)
        previous_bitmap = gui.SelectObject(mem, bitmap)
        brush = gui.CreateSolidBrush(TEAL)
        pen = gui.CreatePen(wc.PS_SOLID, max(1, round(1.6*s)), WHITE)
        previous_pen = gui.SelectObject(mem, pen)
        if s not in self.fonts:
            font = gui.LOGFONT()
            font.lfFaceName, font.lfHeight, font.lfWeight = "Microsoft YaHei UI", -round(13*s), 500
            self.fonts[s] = gui.CreateFontIndirect(font)
        previous_font = gui.SelectObject(mem, self.fonts[s])
        try:
            gui.FillRect(mem, (0, 0, width, height), brush)
            def line(points):
                gui.Polyline(mem, [(round(x*s), round(y*s)) for x, y in points])
            if label == "停止":
                gui.FillRect(mem, tuple(round(n*s) for n in (13, 11, 23, 21)), gui.GetStockObject(wc.WHITE_BRUSH))
            else:
                line([(12, 22), (13, 17), (21, 9), (24, 12), (16, 20), (12, 22)])
            line([(DIVIDER, 8), (DIVIDER, 24)])
            line([(88, 14), (93, 19), (98, 14)])
            gui.SetBkMode(mem, wc.TRANSPARENT)
            gui.SetTextColor(mem, WHITE)
            gui.DrawText(mem, label, -1, (round(29*s), 0, round(DIVIDER*s), height),
                         wc.DT_CENTER | wc.DT_VCENTER | wc.DT_SINGLELINE)
            gui.BitBlt(dc, 0, 0, width, height, mem, 0, 0, wc.SRCCOPY)
        finally:
            gui.SelectObject(mem, previous_font)
            gui.SelectObject(mem, previous_pen)
            gui.SelectObject(mem, previous_bitmap)
            gui.DeleteObject(bitmap)
            gui.DeleteObject(pen)
            gui.DeleteObject(brush)
            gui.DeleteDC(mem)

    def menu(self, hwnd, model, can_undo, has_details):
        menu = gui.CreatePopupMenu()
        try:
            for command, (name, title) in enumerate(MODELS.items(), 1):
                gui.AppendMenu(menu, wc.MF_STRING | (wc.MF_CHECKED if name == model else 0),
                               command, title + "  ·  low")
            gui.AppendMenu(menu, wc.MF_SEPARATOR, 0, "")
            gui.AppendMenu(menu, wc.MF_STRING | (0 if can_undo else wc.MF_GRAYED), UNDO, "恢复润色前的原稿")
            if has_details:
                gui.AppendMenu(menu, wc.MF_STRING, DETAILS, "查看上次整理结果")
            gui.AppendMenu(menu, wc.MF_STRING, EXIT, "退出悬浮润色")
            _, _, right, bottom = gui.GetWindowRect(hwnd)
            return track(menu, wc.TPM_RIGHTALIGN | wc.TPM_RETURNCMD | wc.TPM_NONOTIFY,
                         right, bottom, 0, hwnd, None)
        finally:
            gui.DestroyMenu(menu)
