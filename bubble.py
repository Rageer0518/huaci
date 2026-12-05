# -*- coding: utf-8 -*-
"""划词气泡：真正的逐像素透明窗口（UpdateLayeredWindow）。

Tk 自己画不出平滑边缘（窗口裁剪是硬锯齿），所以这里用 PIL 画整张带 alpha 的图
再贴到屏幕上：投影、半透明材质、细高光边、抗锯齿边缘都能做。

现在支持几种造型（config.json 里 bubble_style 切换）：
    pill        深色胶囊 +「译」   ← 默认
    pill_light  浅色胶囊 +「译」
    dot         深色圆点 +「译」
    dot_light   浅色圆点 +「文A」

气泡不吃鼠标：窗口带 WS_EX_TRANSPARENT；"点了气泡"由全局鼠标钩子按坐标判定并吞掉那一下。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

WS_POPUP = 0x80000000
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOPMOST = 0x00000008
SW_SHOWNOACTIVATE = 4
ULW_ALPHA = 0x02
AC_SRC_OVER, AC_SRC_ALPHA = 0x00, 0x01
DIB_RGB_COLORS = 0

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

user32.DefWindowProcW.argtypes = (wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
user32.DefWindowProcW.restype = LRESULT

S = 4                       # 超采样倍数
SHADOW_PAD = 12             # 投影留白（逻辑像素）

STYLES = ("pill_light", "pill", "dot_light", "dot")

# 每种造型的参数：形状、明暗、字形、字号、高度、左右内边距
SPECS = {
    "pill_light": dict(shape="pill", light=True, glyph="翻译", fs=13, h=32, pad_x=17,
                       tracking=0.9),
    "pill":       dict(shape="pill", light=False, glyph="翻译", fs=13, h=32, pad_x=17,
                       tracking=0.9),
    "dot_light":  dict(shape="circle", light=True, glyph="文A", fs=12, h=28),
    "dot":        dict(shape="circle", light=False, glyph="文A", fs=12, h=28),
}


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD),
                ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG),
                ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
                ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]


# ------------------------------------------------------------------ 渲染
_FONT_CANDIDATES = (
    "C:/Windows/Fonts/Noto Sans SC Medium (TrueType).otf",
    "C:/Windows/Fonts/NotoSansSC-VF.ttf",
    "C:/Windows/Fonts/Noto Sans SC (TrueType).otf",
    "C:/Windows/Fonts/SourceHanSansCN-Light.ttf",
    "C:/Windows/Fonts/Deng.ttf",
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
)


def _font_file(bold=False) -> str:
    for p in _FONT_CANDIDATES:
        if os.path.exists(p):
            return p
    return ""


def _font(px: float, bold=False):
    try:
        return ImageFont.truetype(_font_file(bold), max(6, int(px)))
    except Exception:
        return ImageFont.load_default()


def _shadow(size, radius, dy, blur, alpha, pad):
    W, H = size[0] + pad * 2, size[1] + pad * 2
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(sh)
    d.rounded_rectangle([pad, pad + dy, pad + size[0], pad + size[1] + dy],
                        radius=radius, fill=(0, 0, 0, alpha))
    return sh.filter(ImageFilter.GaussianBlur(blur))


def render(style: str = "pill_light", scale: float = 1.0):
    """画一颗气泡。返回 (图, 投影留白, 芯片宽, 芯片高)，都是物理像素。

    在 S 倍画布上绘制再降采样，所以边缘和字形都是平滑的。
    """
    spec = SPECS.get(style) or SPECS["pill_light"]
    light = spec["light"]
    circle = spec["shape"] == "circle"
    glyph = spec["glyph"]
    fs = spec["fs"]

    ch = max(16, int(round(spec["h"] * scale)))
    fpx = _font(fs * scale * S)
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))

    tracking = spec.get("tracking", 0) * scale * S
    if circle:
        cw = ch
    else:
        tw = (probe.textbbox((0, 0), glyph, font=fpx)[2]
              + tracking * max(0, len(glyph) - 1)) / S
        cw = max(ch, int(round(tw + 2 * spec["pad_x"] * scale)))

    pad = int(round(SHADOW_PAD * scale))
    W, H = (cw + 2 * pad) * S, (ch + 2 * pad) * S
    r = (ch * S) // 2 if circle or spec["shape"] == "pill" else int(ch * 0.3 * S)
    box = [pad * S, pad * S, (pad + cw) * S - 1, (pad + ch) * S - 1]

    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle(
        [box[0], box[1] + int(2.5 * scale * S), box[2], box[3] + int(3.5 * scale * S)],
        radius=r, fill=(0, 0, 0, 92 if light else 118))
    sh = sh.filter(ImageFilter.GaussianBlur(max(1, int(5 * scale * S))))
    img = Image.alpha_composite(img, sh)

    # 主体：竖向微渐变（纯平涂会显得很"死"，一点点渐变就有材质感）
    if light:
        top_col, bot_col, alpha = (255, 255, 255), (244, 244, 247), 246
        border = (0, 0, 0, 36)
    else:
        top_col, bot_col, alpha = (38, 38, 41), (18, 18, 20), 232
        border = (255, 255, 255, 30)

    body = Image.new("RGBA", (cw * S, ch * S))
    bd = ImageDraw.Draw(body)
    for yy in range(ch * S):
        t = yy / max(1, ch * S - 1)
        col = tuple(int(top_col[i] + (bot_col[i] - top_col[i]) * t) for i in range(3))
        bd.line([(0, yy), (cw * S, yy)], fill=col + (alpha,))
    mask = Image.new("L", (cw * S, ch * S), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, cw * S - 1, ch * S - 1], radius=r, fill=255)
    img.paste(body, (box[0], box[1]), mask)

    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box, radius=r, outline=border,
                        width=max(1, int(scale * S * 0.7)))
    fg = (28, 28, 30, 244) if light else (255, 255, 255, 246)
    fg2 = (86, 86, 92, 236) if light else (192, 192, 198, 234)

    if glyph == "文A":
        f1 = _font(fs * scale * S)
        f2 = _font(fs * 0.70 * scale * S)
        b1 = d.textbbox((0, 0), "文", font=f1)
        b2 = d.textbbox((0, 0), "A", font=f2)
        w1, h1 = b1[2] - b1[0], b1[3] - b1[1]
        w2, h2 = b2[2] - b2[0], b2[3] - b2[1]
        gap = int(1.5 * scale * S)
        total = w1 + gap + w2
        x0 = box[0] + (cw * S - total) / 2
        base = box[1] + ch * S / 2 + h1 * 0.35
        d.text((x0 - b1[0], base - h1 - b1[1]), "文", font=f1, fill=fg)
        d.text((x0 + w1 + gap - b2[0], base - h2 - b2[1]), "A", font=f2, fill=fg2)
    else:
        widths = [d.textlength(c, font=fpx) for c in glyph]
        total = sum(widths) + tracking * max(0, len(glyph) - 1)
        b_all = d.textbbox((0, 0), glyph, font=fpx)
        ink_h = b_all[3] - b_all[1]
        y = box[1] + (ch * S - ink_h) / 2 - b_all[1]
        y -= 0.9 * scale * S          # 中文视觉重心偏上，往上收一点才是"正"的
        x = box[0] + (cw * S - total) / 2
        for c, w in zip(glyph, widths):
            d.text((x, y), c, font=fpx, fill=fg)
            x += w + tracking

    out = img.resize((cw + 2 * pad, ch + 2 * pad), Image.LANCZOS)
    return out, pad, cw, ch


# ------------------------------------------------------------------ 窗口
class Bubble:
    CLS = "HuaciBubbleWnd"

    def __init__(self):
        self.hwnd = None
        self._proc = WNDPROC(self._wndproc)
        self._registered = False

    def show(self, img, pad: int, x: int, y: int) -> None:
        """(x, y) 是芯片左上角。"""
        self.hide()
        hwnd = self._create(img.size[0], img.size[1])
        if not hwnd:
            return
        self._paint(hwnd, img, x - pad, y - pad)
        user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
        self.hwnd = hwnd

    def hide(self) -> None:
        if self.hwnd:
            try:
                user32.DestroyWindow(self.hwnd)
            except Exception:
                pass
            self.hwnd = None

    @property
    def visible(self) -> bool:
        return bool(self.hwnd)

    def _register(self):
        if self._registered:
            return
        hinst = ctypes.WinDLL("kernel32").GetModuleHandleW(None)
        wc = WNDCLASSW()
        wc.style = 0
        wc.lpfnWndProc = self._proc
        wc.cbClsExtra = 0
        wc.cbWndExtra = 0
        wc.hInstance = hinst
        wc.hIcon = 0
        wc.hCursor = 0
        wc.hbrBackground = 0
        wc.lpszMenuName = None
        wc.lpszClassName = self.CLS
        user32.RegisterClassW(ctypes.byref(wc))
        self._registered = True

    def _create(self, w: int, h: int):
        self._register()
        hinst = ctypes.WinDLL("kernel32").GetModuleHandleW(None)
        ex = (WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW
              | WS_EX_NOACTIVATE | WS_EX_TOPMOST)
        return user32.CreateWindowExW(ex, self.CLS, "huaci", WS_POPUP,
                                      0, 0, w, h, 0, 0, hinst, None)

    def _paint(self, hwnd, img: Image.Image, x: int, y: int) -> None:
        w, h = img.size
        screen_dc = user32.GetDC(None)
        mem_dc = gdi32.CreateCompatibleDC(screen_dc)

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h            # 负数 = 自上而下
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0        # BI_RGB

        bits = ctypes.c_void_p()
        hbmp = gdi32.CreateDIBSection(mem_dc, ctypes.byref(bmi), DIB_RGB_COLORS,
                                      ctypes.byref(bits), None, 0)
        if not hbmp:
            gdi32.DeleteDC(mem_dc)
            user32.ReleaseDC(None, screen_dc)
            return

        # UpdateLayeredWindow 要的是"预乘 alpha"的 BGRA。给直通 alpha 的话，
        # 半透明像素会被 GDI 按亮色叠上去 —— 表现就是胶囊周围一圈白雾/白方块。
        r, g, b, a = img.split()
        pre = Image.merge("RGBA", (ImageChops.multiply(r, a),
                                   ImageChops.multiply(g, a),
                                   ImageChops.multiply(b, a), a))
        data = pre.tobytes("raw", "BGRA")
        ctypes.memmove(bits, data, len(data))

        gdi32.SelectObject(mem_dc, hbmp)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        size = wt.SIZE(w, h)
        src = wt.POINT(0, 0)
        dst = wt.POINT(int(x), int(y))
        user32.UpdateLayeredWindow(hwnd, screen_dc, ctypes.byref(dst),
                                   ctypes.byref(size), mem_dc, ctypes.byref(src),
                                   0, ctypes.byref(blend), ULW_ALPHA)

        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(None, screen_dc)

    def _wndproc(self, hwnd, msg, wparam, lparam):
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
