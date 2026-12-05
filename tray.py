# -*- coding: utf-8 -*-
"""系统托盘图标（通知区域），纯 ctypes 调 Shell_NotifyIcon，不依赖 pystray。

要点：CreateWindow 和消息循环必须在同一个线程里，所以这里单开一个线程跑；
菜单动作通过回调交回主线程（Tk）处理，绝不在这里碰界面。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import sys
import threading
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WM_APP = 0x8000
WM_TRAY = WM_APP + 1
WM_COMMAND = 0x0111
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002
WM_NULL = 0x0000

WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205

NIM_ADD, NIM_MODIFY, NIM_DELETE = 0x0, 0x1, 0x2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 0x1, 0x2, 0x4

MF_STRING, MF_SEPARATOR, MF_CHECKED = 0x0, 0x800, 0x8
TPM_RETURNCMD, TPM_RIGHTBUTTON, TPM_NONOTIFY = 0x0100, 0x0002, 0x0080

IMAGE_ICON = 1
LR_LOADFROMFILE, LR_DEFAULTSIZE = 0x10, 0x40

ID_SETTINGS, ID_TOGGLE, ID_QUIT = 1, 2, 3

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

user32.DefWindowProcW.argtypes = (wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
user32.DefWindowProcW.restype = LRESULT


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("hWnd", wt.HWND),
        ("uID", wt.UINT),
        ("uFlags", wt.UINT),
        ("uCallbackMessage", wt.UINT),
        ("hIcon", wt.HICON),
        ("szTip", wt.WCHAR * 128),
        ("dwState", wt.DWORD),
        ("dwStateMask", wt.DWORD),
        ("szInfo", wt.WCHAR * 256),
        ("uVersion", wt.UINT),
        ("szInfoTitle", wt.WCHAR * 64),
        ("dwInfoFlags", wt.DWORD),
        ("guidItem", GUID),
        ("hBalloonIcon", wt.HICON),
    ]


class NOTIFYICONIDENTIFIER(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT),
                ("guidItem", GUID)]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wt.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wt.HINSTANCE),
        ("hIcon", wt.HICON),
        ("hCursor", wt.HANDLE),
        ("hbrBackground", wt.HBRUSH),
        ("lpszMenuName", wt.LPCWSTR),
        ("lpszClassName", wt.LPCWSTR),
    ]


class Tray:
    """一个托盘图标 + 右键菜单。动作：settings / toggle / quit。"""

    def __init__(self, icon_path: str, tooltip: str = "划词译", on_action=None):
        self.icon_path = icon_path
        self.tooltip = (tooltip or "划词译")[:127]
        self.on_action = on_action or (lambda a: None)
        self.hwnd = None
        self.paused = False
        self._thread = None
        self._hicon = None
        self._nid = None
        self._ready = threading.Event()
        self.rect = None
        self.debug = None
        self._proc_ptr = WNDPROC(self._wndproc)
        self._cls = "HuaciTrayWnd"

    # ------------------------------------------------------------ 对外
    def start(self, wait: float = 2.0) -> bool:
        self._thread = threading.Thread(target=self._run, name="tray", daemon=True)
        self._thread.start()
        return self._ready.wait(wait)

    def stop(self) -> None:
        try:
            if self.hwnd:
                user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
        except Exception:
            pass

    def set_paused(self, paused: bool) -> None:
        self.paused = bool(paused)

    @property
    def alive(self) -> bool:
        return bool(self.hwnd)

    # ------------------------------------------------------------ 线程内部
    def _run(self):
        try:
            self._create_window()
            self._add_icon()
            self._ready.set()
            # 有些机器上注册表项是"添加之后"才被 shell 写出来的，
            # 稍后再补一次，避免这一登录周期里图标还藏在折叠区。
            threading.Thread(target=self._late_promote, daemon=True).start()
            msg = wt.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception:
            self._ready.set()

    def _create_window(self):
        hinst = kernel32.GetModuleHandleW(None)
        wc = WNDCLASSW()
        wc.style = 0
        wc.lpfnWndProc = self._proc_ptr
        wc.cbClsExtra = 0
        wc.cbWndExtra = 0
        wc.hInstance = hinst
        wc.hIcon = 0
        wc.hCursor = 0
        wc.hbrBackground = 0
        wc.lpszMenuName = None
        wc.lpszClassName = self._cls
        user32.RegisterClassW(ctypes.byref(wc))
        # 注意：不能用 HWND_MESSAGE。shell 的托盘点击回调对 message-only 窗口
        # 不生效（图标能出现，但点它/右键都没反应）。用一个屏幕外的小 popup 窗口。
        WS_POPUP = 0x80000000
        WS_EX_TOOLWINDOW = 0x00000080
        self.hwnd = user32.CreateWindowExW(
            WS_EX_TOOLWINDOW, self._cls, "Huaci", WS_POPUP,
            -32000, -32000, 1, 1, 0, 0, hinst, None)
        if not self.hwnd:
            raise OSError("CreateWindowEx 失败")

    def _load_icon(self) -> int:
        try:
            if self.icon_path and os.path.exists(self.icon_path):
                h = user32.LoadImageW(None, self.icon_path, IMAGE_ICON, 0, 0,
                                      LR_LOADFROMFILE | LR_DEFAULTSIZE)
                if h:
                    return h
        except Exception:
            pass
        return user32.LoadIconW(None, ctypes.c_void_p(32512))  # IDI_APPLICATION

    def _add_icon(self):
        self._add_icon_raw()
        # Win11 默认把新出现的托盘图标塞进 "^" 折叠区。写一次 IsPromoted=1
        # 就能让它常显在任务栏上；写完重新添加一次图标让它立刻生效。
        if self._promote():
            self._remove_icon()
            self._add_icon_raw()

    def _add_icon_raw(self):
        self._hicon = self._load_icon()
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = self._hicon
        nid.szTip = self.tooltip
        self._nid = nid
        if shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)):
            self.rect = self.get_rect()

    def _promote(self) -> bool:
        """把本程序的托盘项标记为"始终显示"。返回是否做了改动。"""
        try:
            import winreg
            exe = sys.executable.lower()
            base = r"Control Panel\NotifyIconSettings"
            changed = False
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base) as root_key:
                i = 0
                while True:
                    try:
                        name = winreg.EnumKey(root_key, i)
                    except OSError:
                        break
                    i += 1
                    try:
                        with winreg.OpenKey(root_key, name) as sub:
                            path = str(winreg.QueryValueEx(sub, "ExecutablePath")[0]).lower()
                            try:
                                uid = int(winreg.QueryValueEx(sub, "UID")[0])
                            except OSError:
                                uid = -1
                    except OSError:
                        continue
                    if uid != 1 or path != exe:
                        continue
                    try:
                        cur = int(winreg.QueryValueEx(sub, "IsPromoted")[0])
                    except OSError:
                        cur = -1
                    if cur == 1:
                        continue
                    with winreg.OpenKey(root_key, name, 0, winreg.KEY_SET_VALUE) as wsub:
                        winreg.SetValueEx(wsub, "IsPromoted", 0, winreg.REG_DWORD, 1)
                    changed = True
            return changed
        except Exception:
            return False

    def _late_promote(self):
        try:
            time.sleep(1.4)
            if self.hwnd and self._promote():
                self._remove_icon()
                self._add_icon_raw()
        except Exception:
            pass

    def get_rect(self):
        """图标在屏幕上的矩形；拿不到返回 None。"""
        try:
            ident = NOTIFYICONIDENTIFIER()
            ident.cbSize = ctypes.sizeof(NOTIFYICONIDENTIFIER)
            ident.hWnd = self.hwnd
            ident.uID = 1
            r = wt.RECT()
            hr = shell32.Shell_NotifyIconGetRect(ctypes.byref(ident), ctypes.byref(r))
            if hr == 0:
                return (r.left, r.top, r.right, r.bottom)
        except Exception:
            pass
        return None

    def _remove_icon(self):
        try:
            if self._nid is not None:
                shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid))
                self._nid = None
        except Exception:
            pass

    # ------------------------------------------------------------ 消息
    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_TRAY:
                if self.debug:
                    self.debug(f"WM_TRAY wparam={wparam} lparam={lparam}")
                if lparam in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                    self.on_action("settings")
                elif lparam == WM_RBUTTONUP:
                    self._show_menu()
                return 0
            if msg == WM_CLOSE:
                self._remove_icon()
                user32.DestroyWindow(hwnd)
                self.hwnd = None
                return 0
            if msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
        except Exception:
            pass
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _show_menu(self):
        menu = user32.CreatePopupMenu()
        user32.AppendMenuW(menu, MF_STRING, ID_SETTINGS, "打开设置")
        flags = MF_STRING | (MF_CHECKED if self.paused else 0)
        user32.AppendMenuW(menu, flags, ID_TOGGLE,
                           "恢复划词" if self.paused else "暂停划词")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, ID_QUIT, "退出划词译")

        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(self.hwnd)
        cmd = user32.TrackPopupMenu(
            menu, TPM_RETURNCMD | TPM_RIGHTBUTTON | TPM_NONOTIFY,
            pt.x, pt.y, 0, self.hwnd, None)
        user32.PostMessageW(self.hwnd, WM_NULL, 0, 0)
        user32.DestroyMenu(menu)

        if cmd == ID_SETTINGS:
            self.on_action("settings")
        elif cmd == ID_TOGGLE:
            self.on_action("toggle")
        elif cmd == ID_QUIT:
            self.on_action("quit")
