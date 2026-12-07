# -*- coding: utf-8 -*-
"""Windows 底层能力封装（零第三方依赖，只用 ctypes + pywin32 自带的 win32clipboard）。

提供：
  * set_dpi_aware()        进程声明 DPI 感知，保证坐标/尺寸在高分屏上正确
  * GlobalHooks            全局低级鼠标/键盘钩子（WH_MOUSE_LL / WH_KEYBOARD_LL）
  * copy_selection()       读取"当前焦点窗口里被选中的文字"（备份剪贴板 → Ctrl+C → 读取 → 还原）
  * set_clipboard_text()   写剪贴板
  * cursor_pos()           当前鼠标屏幕坐标
  * work_area(x, y)        鼠标所在显示器的可用区域
  * set_region_round / set_region_ellipse / make_noactivate  让无边框窗口变圆角且不抢焦点
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import threading
import time

import win32clipboard
import win32con

# ---------------------------------------------------------------- Win32 句柄
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

WH_MOUSE_LL, WH_KEYBOARD_LL = 14, 13
WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP = 0x0200, 0x0201, 0x0202
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105

VK_CONTROL, VK_SHIFT, VK_MENU, VK_LWIN, VK_RWIN, VK_ESCAPE = 0x11, 0x10, 0x12, 0x5B, 0x5C, 0x1B

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002

ULONG_PTR = ctypes.c_size_t
LRESULT = ctypes.c_ssize_t


# ---------------------------------------------------------------- DPI
def set_dpi_aware() -> None:
    """尽量声明 Per-Monitor V2 DPI 感知；老系统退化为 System DPI 感知。"""
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PMv2
        return
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


def dpi_scale() -> float:
    """主屏缩放比例（1.0 = 96 DPI，1.5 = 150%）。"""
    try:
        dc = user32.GetDC(0)
        dpi = gdi32.GetDeviceCaps(dc, 88)  # LOGPIXELSX
        user32.ReleaseDC(0, dc)
        return max(1.0, dpi / 96.0)
    except Exception:
        return 1.0


# ---------------------------------------------------------------- 剪贴板
def clipboard_text(retries: int = 20):
    """读剪贴板文本；没有文本内容返回 None。剪贴板被占用时短暂重试。"""
    for _ in range(retries):
        try:
            win32clipboard.OpenClipboard()
        except Exception:
            time.sleep(0.02)
            continue
        try:
            if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
            return None
        except Exception:
            return None
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass
    return None


def clipboard_has_nontext(retries: int = 10) -> bool:
    """剪贴板里是否有图片/文件等非文本内容（用于决定要不要还原）。"""
    for _ in range(retries):
        try:
            win32clipboard.OpenClipboard()
        except Exception:
            time.sleep(0.02)
            continue
        try:
            if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                return False
            return win32clipboard.EnumClipboardFormats(0) != 0
        except Exception:
            return False
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass
    return False


def set_clipboard_text(text: str, retries: int = 20) -> bool:
    for _ in range(retries):
        try:
            win32clipboard.OpenClipboard()
        except Exception:
            time.sleep(0.02)
            continue
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
            return True
        except Exception:
            return False
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass
    return False


def clipboard_seq() -> int:
    return user32.GetClipboardSequenceNumber()


# ---------------------------------------------------------------- 模拟按键
class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = (wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wt.UINT

# 关键：64 位下句柄必须按 HMODULE 返回，否则会被截断成 32 位，钩子装不上
kernel32.GetModuleHandleW.restype = wt.HMODULE
kernel32.GetModuleHandleW.argtypes = (wt.LPCWSTR,)
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetClipboardSequenceNumber.restype = wt.DWORD


def _key_input(vk: int, up: bool) -> INPUT:
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.ki = KEYBDINPUT(wVk=vk, wScan=0, dwFlags=KEYEVENTF_KEYUP if up else 0,
                        time=0, dwExtraInfo=0)
    return inp


def send_ctrl(key: str = "C") -> None:
    """模拟按下 Ctrl + <key>。"""
    vk = ord(key.upper())
    arr = (INPUT * 4)()
    arr[0] = _key_input(VK_CONTROL, False)
    arr[1] = _key_input(vk, False)
    arr[2] = _key_input(vk, True)
    arr[3] = _key_input(VK_CONTROL, True)
    user32.SendInput(4, arr, ctypes.sizeof(INPUT))


def _key_down(vk: int) -> bool:
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def modifiers_free() -> bool:
    """Ctrl / Shift / Alt / Win 是否都已松开。"""
    return not any(_key_down(vk) for vk in
                   (VK_CONTROL, VK_SHIFT, VK_MENU, VK_LWIN, VK_RWIN))


def wait_modifiers_free(timeout: float = 0.6) -> bool:
    """等用户松开修饰键。热键是在"按下"那一刻触发的，此时 Ctrl/Shift 还按着，
    这时发 Ctrl+C 会变成 Ctrl+Shift+C，多数程序不认，复制就会失败。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if modifiers_free():
            return True
        time.sleep(0.008)
    return False


def copy_selection(timeout: float = 0.65, restore: bool = True):
    """取当前焦点窗口里选中的文字。

    做法：等修饰键松开 → 记录剪贴板序号 → 备份文本 → 模拟 Ctrl+C → 等序号变化
    → 读文本 → 还原备份。返回去空白后的文本；没选中/被程序禁止复制时返回 None。
    """
    wait_modifiers_free(0.6)
    seq_before = clipboard_seq()
    saved_text = clipboard_text() if restore else None
    saved_nontext = clipboard_has_nontext() if restore else False

    send_ctrl("C")

    deadline = time.time() + timeout
    while time.time() < deadline:
        if clipboard_seq() != seq_before:
            break
        time.sleep(0.01)

    changed = clipboard_seq() != seq_before
    got = clipboard_text() if changed else None

    if restore and changed:
        if saved_text is not None:
            time.sleep(0.03)
            if clipboard_text() == got:      # 没被别的程序再次改写才还原
                set_clipboard_text(saved_text)
        elif not saved_nontext:
            pass                              # 原本是空剪贴板，留着我们复制到的文字

    return (got or "").strip() or None


# ---------------------------------------------------------------- 坐标与显示器
class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


user32.GetCursorPos.argtypes = (ctypes.POINTER(POINT),)
user32.GetCursorPos.restype = wt.BOOL


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", RECT),
                ("rcWork", RECT), ("dwFlags", wt.DWORD)]


def cursor_pos():
    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


class CURSORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("flags", wt.DWORD),
                ("hCursor", ctypes.c_void_p), ("ptScreenPos", POINT)]


_IDC_IBEAM = 32513
# 已知的"非文本"光标：箭头、手型、各种缩放、等待、禁止……
# 反过来判断（不在这些里就算文本区）比只认标准 I 型更宽容：
# 不少编辑器用自定义 I 型光标，严格比对会漏掉它们。
_NON_TEXT_IDS = (32512, 32514, 32515, 32516, 32642, 32643, 32644,
                 32645, 32646, 32648, 32649, 32650, 32651, 32652, 32653)
_non_text_handles = None


def is_text_cursor() -> bool:
    """当前鼠标是否处在"可以划选文字"的区域。

    用来避免拖窗口标题栏、拖滚动条时也弹气泡 —— 那里光标是箭头。
    """
    global _non_text_handles
    try:
        ci = CURSORINFO()
        ci.cbSize = ctypes.sizeof(CURSORINFO)
        if not user32.GetCursorInfo(ctypes.byref(ci)):
            return False
        if not ci.hCursor:
            return False
        if _non_text_handles is None:
            _non_text_handles = {
                user32.LoadCursorW(None, ctypes.c_void_p(i)) for i in _NON_TEXT_IDS}
            _non_text_handles.discard(0)
        return ci.hCursor not in _non_text_handles
    except Exception:
        return False


def virtual_screen():
    """整个桌面（含多显示器）的边界：(x, y, width, height)。"""
    try:
        return (user32.GetSystemMetrics(76), user32.GetSystemMetrics(77),
                user32.GetSystemMetrics(78), user32.GetSystemMetrics(79))
    except Exception:
        return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def work_area(x: int = None, y: int = None):
    """返回鼠标（或指定点）所在显示器的可用区域 (left, top, right, bottom)。"""
    if x is None:
        x, y = cursor_pos()
    pt = POINT(x, y)
    MONITOR_DEFAULTTONEAREST = 2
    hmon = user32.MonitorFromPoint(pt, MONITOR_DEFAULTTONEAREST)
    if not hmon:
        return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
        return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    r = mi.rcWork
    return r.left, r.top, r.right, r.bottom


# ---------------------------------------------------------------- 窗口形状 / 不抢焦点
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = (wt.HWND, ctypes.c_int, ctypes.c_ssize_t)


def make_noactivate(hwnd: int) -> None:
    """让窗口点击时不夺走前台焦点（划词的原程序才不会丢失选区）。"""
    try:
        style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE,
                                 style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
    except Exception:
        pass


def set_region_round(hwnd: int, w: int, h: int, r: int) -> None:
    """把窗口裁剪成圆角矩形。"""
    try:
        rgn = gdi32.CreateRoundRectRgn(0, 0, int(w) + 1, int(h) + 1, int(r), int(r))
        if rgn:
            user32.SetWindowRgn(hwnd, rgn, True)
    except Exception:
        pass


def set_region_ellipse(hwnd: int, w: int, h: int) -> None:
    """把窗口裁剪成椭圆（圆形气泡用）。"""
    try:
        rgn = gdi32.CreateEllipticRgn(0, 0, int(w) + 1, int(h) + 1)
        if rgn:
            user32.SetWindowRgn(hwnd, rgn, True)
    except Exception:
        pass


# ---------------------------------------------------------------- 全局钩子
class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, ctypes.c_size_t, ctypes.c_void_p)

user32.SetWindowsHookExW.argtypes = (ctypes.c_int, HOOKPROC, wt.HMODULE, wt.DWORD)
user32.SetWindowsHookExW.restype = ctypes.c_void_p
user32.CallNextHookEx.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_void_p)
user32.CallNextHookEx.restype = LRESULT


def _mods_down() -> dict:
    def down(vk):
        return bool(user32.GetAsyncKeyState(vk) & 0x8000)
    return {"ctrl": down(VK_CONTROL), "shift": down(VK_SHIFT), "alt": down(VK_MENU)}


class GlobalHooks:
    """全局低级键鼠钩子。

    handler(event: dict) -> bool
        event 类型：
          {"type": "down",      "x", "y"}                左键按下
          {"type": "up",        "x", "y"}                左键抬起
          {"type": "drag_end",  "x", "y"}                一次"按住拖动"结束（= 划选）
          {"type": "key", "vk", "ctrl", "shift", "alt", "down"}   按键
        返回值 True 表示吞掉这次按键（不传给前台程序）。
    """

    def __init__(self, handler):
        self.handler = handler
        self._down_pt = None       # (x, y, t)
        self._drag = 0.0
        self._started_on_text = False
        self._keys = set()         # 已按下的键，用来过滤"按住不放"的重复事件
        self._thread = None
        self._h_mouse = None
        self._h_kb = None
        self._cb_mouse = HOOKPROC(self._mouse_proc)
        self._cb_kb = HOOKPROC(self._keyboard_proc)

    # -- 鼠标 ------------------------------------------------------
    def _mouse_proc(self, ncode, wparam, lparam):
        if ncode >= 0:
            try:
                info = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                x, y = info.pt.x, info.pt.y
                if wparam == WM_LBUTTONDOWN:
                    self._down_pt = (x, y, time.time())
                    self._drag = 0.0
                    self._started_on_text = is_text_cursor()
                    if self._emit({"type": "down", "x": x, "y": y}):
                        return 1
                elif wparam == WM_MOUSEMOVE and self._down_pt:
                    dx, dy = x - self._down_pt[0], y - self._down_pt[1]
                    self._drag = max(self._drag, (dx * dx + dy * dy) ** 0.5)
                elif wparam == WM_LBUTTONUP:
                    drag = self._drag
                    started = self._down_pt
                    self._down_pt = None
                    self._drag = 0.0
                    swallow = self._emit({"type": "up", "x": x, "y": y})
                    if started:
                        # 除了记移动距离，也看"按下点 → 抬起点"的直线距离：
                        # 有些输入路径不产生 move 事件，但划选一定会停在不同位置。
                        dx, dy = x - started[0], y - started[1]
                        drag = max(drag, (dx * dx + dy * dy) ** 0.5)
                        elapsed = time.time() - started[2]
                        if drag >= 5 and elapsed < 6.0:
                            self._emit({"type": "drag_end", "x": x, "y": y,
                                        "text": self._started_on_text})
                    if swallow:
                        return 1
            except Exception:
                pass
        return user32.CallNextHookEx(None, ncode, wparam, lparam)

    # -- 键盘 ------------------------------------------------------
    def _keyboard_proc(self, ncode, wparam, lparam):
        if ncode >= 0:
            try:
                info = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                vk = info.vkCode
                if wparam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                    if vk in self._keys:          # 长按重复，忽略
                        return user32.CallNextHookEx(None, ncode, wparam, lparam)
                    self._keys.add(vk)
                    m = _mods_down()
                    swallow = self._emit({"type": "key", "vk": vk,
                                          "ctrl": m["ctrl"], "shift": m["shift"],
                                          "alt": m["alt"], "down": True})
                    if swallow:
                        return 1
                elif wparam in (WM_KEYUP, WM_SYSKEYUP):
                    self._keys.discard(vk)
            except Exception:
                pass
        return user32.CallNextHookEx(None, ncode, wparam, lparam)

    def _emit(self, event) -> bool:
        try:
            return bool(self.handler(event))
        except Exception:
            return False

    # -- 生命周期 --------------------------------------------------
    def start(self):
        self._thread = threading.Thread(target=self._run, name="hooks", daemon=True)
        self._thread.start()

    def _run(self):
        hmod = kernel32.GetModuleHandleW(None)
        self._h_mouse = user32.SetWindowsHookExW(WH_MOUSE_LL, self._cb_mouse, hmod, 0)
        self._h_kb = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._cb_kb, hmod, 0)
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    @property
    def mouse_ok(self):
        return bool(self._h_mouse)

    @property
    def keyboard_ok(self):
        return bool(self._h_kb)


# ---------------------------------------------------------------- 单实例
def acquire_single_instance(name: str = "HuaciTranslator.SingleInstance"):
    """返回 (mutex, is_first)。已存在同名实例则 is_first=False。"""
    mutex = kernel32.CreateMutexW(None, False, name)
    already = ctypes.get_last_error() == 183 or kernel32.GetLastError() == 183
    return mutex, not already
