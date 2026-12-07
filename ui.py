# -*- coding: utf-8 -*-
"""界面层：划词后的圆形小气泡、翻译面板、设置窗口、提示条。

几个关键决定：
  * 气泡/面板带 WS_EX_NOACTIVATE —— 点击不抢焦点，源程序的选区才不会丢。
  * 不用 Text 控件显示译文，而是自己按像素宽度折行后交给 Label。原因：Tk 的自动折行
    会把一整段中文当成"一个单词"，导致首行只放得下英文；而且它报的行数不准，面板高度
    会算错、被裁掉一行。自己折行后高度是确定的。
  * 无边框 + 圆角 + 置顶 + 淡入，尺寸按系统缩放。
"""
from __future__ import annotations

import base64
import io
import os
import tkinter as tk
from tkinter import font as tkfont

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import bubble
import sys_win


# ------------------------------------------------------------------ 主题
class T:
    BG = "#1C1C1E"          # 面板底色（近黑，略带暖）
    SURFACE = "#2C2C2E"     # 输入框 / 次级面
    BG_SOFT = "#3A3A3C"
    HAIR = "#3A3A3C"
    SELECT = "#48484A"      # 选中态填充
    TEXT = "#F2F2F7"
    DIM = "#AEAEB2"
    FAINT = "#8E8E93"
    ACCENT = "#0A84FF"      # 只在少数地方用：保存、已复制、聚焦
    ACCENT_HI = "#3D9BFF"
    ACCENT_INK = "#FFFFFF"
    DANGER = "#FF453A"


# 字号（96 DPI 下的像素，运行时按缩放换算）—— 屏幕上偏大一点更舒服
F_TRANS, F_ORIG, F_META, F_FOOT = 16.5, 12.5, 11.5, 10.5


def _hwnd(win: tk.Misc) -> int:
    try:
        h = win.winfo_id()
        parent = sys_win.user32.GetParent(h)
        return parent or h
    except Exception:
        return 0


def point_in(rect, x, y) -> bool:
    if not rect:
        return False
    l, t, r, b = rect
    return l <= x <= r and t <= y <= b


def pick_family() -> str:
    try:
        fams = set(tkfont.families())
    except Exception:
        fams = set()
    for name in ("Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI"):
        if name in fams:
            return name
    return "Segoe UI"


# ------------------------------------------------------------------ 折行
_CJK_RANGES = (
    (0x2E80, 0x303F), (0x3040, 0x30FF), (0x3400, 0x4DBF), (0x4E00, 0x9FFF),
    (0xAC00, 0xD7AF), (0xF900, 0xFAFF), (0xFE30, 0xFE4F), (0xFF00, 0xFF60),
    (0xFFE0, 0xFFE6),
)
NO_START = set("，。、；：！？）」』】》〉·…%〕”’,.;:!?)]}\"'·")
NO_END = set("（「『【《〈〔([{\"'")


def _is_cjk(ch: str) -> bool:
    o = ord(ch)
    for lo, hi in _CJK_RANGES:
        if lo <= o <= hi:
            return True
    return False


def _units(para: str):
    """切成折行单元：中文/全角标点逐字，英文按词，空格单独。"""
    out, i, n = [], 0, len(para)
    while i < n:
        c = para[i]
        if c == " ":
            out.append(" ")
            i += 1
        elif _is_cjk(c):
            out.append(c)
            i += 1
        else:
            j = i
            while j < n and para[j] != " " and not _is_cjk(para[j]):
                j += 1
            out.append(para[i:j])
            i = j
    return out


def wrap_text(text: str, font: tkfont.Font, width: int, max_lines: int = None):
    """按像素宽度折行，返回 (行列表, 是否被截断)。不溢出、标点不落行首。"""
    width = max(40, int(width))
    lines = []
    for para in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        cur, curw = "", 0.0
        for u in _units(para):
            if u == " ":
                if cur:
                    cur += " "
                    curw += font.measure(" ")
                continue
            w = font.measure(u)
            if not cur:
                if u[0] in NO_START and lines:
                    lines[-1] += u
                    continue
                cur, curw = u, w
            elif curw + w <= width:
                cur += u
                curw += w
            elif u[0] in NO_START:
                cur += u                      # 标点悬挂，允许轻微溢出
                curw += w
            else:
                tail = ""
                while cur and cur[-1] in NO_END and len(cur) > 1:
                    tail = cur[-1] + tail
                    cur = cur[:-1]
                lines.append(cur.rstrip())
                cur = tail + u
                curw = font.measure(cur)
        lines.append(cur.rstrip())
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and font.measure(last + "…") > width:
            last = last[:-1]
        lines[-1] = last + "…"
        return [ln for ln in lines if ln != ""] or ["…"], True
    return lines, False



# ------------------------------------------------------------------ 圆角胶囊（图片渲染）
# Tk 的 Label 画不出圆角，方角按钮一眼就是"网页感"。这里用 PIL 画好带 alpha 的胶囊，
# 再以 PNG 塞进 Tk（PhotoImage 支持 base64 PNG），圆角和字都是抗锯齿的。
_CHIP_CACHE = {}


def _font_file(text: str = "") -> str:
    """按文字挑字体：PIL 没有字体回退，韩文得单独用 Malgun Gothic。"""
    hangul = any(0xAC00 <= ord(c) <= 0xD7AF or 0x1100 <= ord(c) <= 0x11FF
                 for c in text)
    if hangul:
        for p in ("C:/Windows/Fonts/malgun.ttf", "C:/Windows/Fonts/malgunbd.ttf"):
            if os.path.exists(p):
                return p
    for p in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyhbd.ttc",
              "C:/Windows/Fonts/simhei.ttf"):
        if os.path.exists(p):
            return p
    return ""


def _chip_png(text: str, px: int, fill, fg, radius: int, pad_x: int,
              height: int, bold: bool = False) -> str:
    key = (text, px, fill, fg, radius, pad_x, height, bold)
    if key in _CHIP_CACHE:
        return _CHIP_CACHE[key]
    S = 3
    try:
        f = ImageFont.truetype(_font_file(text), int(px * S))
    except Exception:
        f = ImageFont.load_default()

    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    bbox = probe.textbbox((0, 0), text, font=f)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    w = int(tw / S) + pad_x * 2
    h = int(height)

    img = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if fill:
        d.rounded_rectangle([0, 0, w * S - 1, h * S - 1], radius=radius * S, fill=fill)
    d.text(((w * S - tw) / 2 - bbox[0], (h * S - th) / 2 - bbox[1]),
           text, font=f, fill=fg)

    out = img.resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, "PNG")
    b64 = base64.b64encode(buf.getvalue()).decode()
    _CHIP_CACHE[key] = b64
    return b64


_ICON_CACHE = {}


def _hex_rgb(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


_ICON_FONT_CANDIDATES = (
    "C:/Windows/Fonts/SegoeIcons.ttf",      # Win11：Segoe Fluent Icons
    "C:/Windows/Fonts/segmdl2.ttf",         # Win10：Segoe MDL2 Assets
)
# 现成的系统图标，不再自己画
_ICON_GLYPHS = {
    "copy": "\uE8C8",
    "pin": "\uE718",          # 未钉：横放的图钉（动作）
    "pin_on": "\uE840",       # 已钉：斜放的实心图钉（状态）
    "check": "\uE8FB",
    "close": "\uE711",
}


def _icon_font():
    for path in _ICON_FONT_CANDIDATES:
        if os.path.exists(path):
            return path
    return None


def _icon_png(name: str, size: int, color, bg, filled: bool = False,
              scale: float = 1.0, pill=None, box=None) -> str:
    """系统图标字体的字形 → 图像；可选在外面套一个圆角"胶囊"当按钮容器。

    pill: None / (r,g,b,a) —— 有值时画成按钮：胶囊底 + 居中图标。
    box:  (w, h) 逻辑像素，按钮外框尺寸。
    """
    key = (name, size, tuple(color), tuple(bg), filled, round(scale, 2),
           pill, box)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]

    glyph = "pin_on" if (name == "pin" and filled) else name
    ch = _ICON_GLYPHS.get(glyph)
    font_path = _icon_font()
    if not ch or not font_path:
        return _icon_png_fallback(name, size, color, bg, filled, scale)

    S = 4
    icon_px = int(round(size * scale))
    if box:
        bw, bh = int(round(box[0] * scale)), int(round(box[1] * scale))
    else:
        bw, bh = icon_px, icon_px
    W, H = bw * S, bh * S

    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if pill:
        r = int(round(bh * 0.5))      # 真正的胶囊
        d.rounded_rectangle([0, 0, W - 1, H - 1], radius=r, fill=pill)

    try:
        f = ImageFont.truetype(font_path, icon_px * S)
        # 先把字形画到独立图层，加粗一点点再合成（16px 下 1px 笔画太飘）
        glyph_img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glyph_img)
        b = gd.textbbox((0, 0), ch, font=f)
        gw, gh = b[2] - b[0], b[3] - b[1]
        gd.text(((W - gw) / 2 - b[0], (H - gh) / 2 - b[1]), ch, font=f,
                fill=tuple(color) + (255,))
        glyph_img = glyph_img.filter(ImageFilter.MaxFilter(3))
        img = Image.alpha_composite(img, glyph_img)
    except Exception:
        return _icon_png_fallback(name, size, color, bg, filled, scale)

    out = img.resize((bw, bh), Image.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, "PNG")
    b64 = base64.b64encode(buf.getvalue()).decode()
    _ICON_CACHE[key] = b64
    return b64


def _icon_png_fallback(name, size, color, bg, filled=False, scale=1.0):
    """没有图标字体时的退路：手绘。"""
    key = ("fallback", name, size, tuple(color), tuple(bg), filled, round(scale, 2))
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]

    S = 4
    n = int(round(size * scale * S))
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = tuple(color) + (255,)
    b = tuple(bg) + (255,)
    lw = max(1, int(round(1.5 * scale * S)))
    if name == "copy":
        r = int(n * 0.15)
        d.rounded_rectangle([n * 0.16, n * 0.16, n * 0.66, n * 0.66],
                            radius=r, outline=c, width=lw)
        d.rounded_rectangle([n * 0.34, n * 0.34, n * 0.84, n * 0.84],
                            radius=r, fill=b, outline=c, width=lw)
    elif name == "check":
        w = max(2, int(round(1.9 * scale * S)))
        d.line([n * 0.20, n * 0.52, n * 0.42, n * 0.74], fill=c, width=w)
        d.line([n * 0.42, n * 0.74, n * 0.82, n * 0.26], fill=c, width=w)
    elif name == "close":
        w = max(2, int(round(1.6 * scale * S)))
        d.line([n * 0.25, n * 0.25, n * 0.75, n * 0.75], fill=c, width=w)
        d.line([n * 0.75, n * 0.25, n * 0.25, n * 0.75], fill=c, width=w)
    elif name == "pin":
        d.rounded_rectangle([n * 0.28, n * 0.10, n * 0.72, n * 0.25],
                            radius=int(n * 0.05), fill=c if filled else b,
                            outline=c, width=lw)
        body = [(n * 0.36, n * 0.27), (n * 0.64, n * 0.27),
                (n * 0.56, n * 0.52), (n * 0.44, n * 0.52)]
        d.polygon(body, fill=c if filled else b, outline=c)
        d.line([n * 0.5, n * 0.52, n * 0.5, n * 0.90], fill=c, width=lw)

    out = img.resize((int(round(size * scale)), int(round(size * scale))),
                     Image.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, "PNG")
    b64 = base64.b64encode(buf.getvalue()).decode()
    _ICON_CACHE[key] = b64
    return b64


_ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icons")
_ICON_PNG_CACHE = {}


def _icon_image(name, color, px):
    """把 assets/icons 里的白色图标着色并缩放到 px。返回 RGBA 或 None。"""
    path = os.path.join(_ICON_DIR, f"{name}.png")
    if not os.path.exists(path):
        return None
    key = (name, px)
    base = _ICON_PNG_CACHE.get(key)
    if base is None:
        try:
            img = Image.open(path).convert("RGBA")
        except Exception:
            return None
        img = img.resize((max(1, px), max(1, px)), Image.LANCZOS)
        _ICON_PNG_CACHE[key] = img
        base = img
    solid = Image.new("RGBA", base.size, tuple(color) + (255,))
    solid.putalpha(base.getchannel("A"))
    return solid


def _paste_icon(img, name, color, scale, cw, chh, x0=0):
    """在 (cw, chh) 的格子里居中贴一个图标，再贴到 img 的 (x0, 0)。返回是否成功。"""
    px = int(round(16 * scale * 4))          # 与外层 4 倍超采样一致
    icon = _icon_image(name, color, px)
    if icon is None:
        return False
    cell = Image.new("RGBA", (cw, chh), (0, 0, 0, 0))
    cell.paste(icon, ((cw - icon.width) // 2, (chh - icon.height) // 2), icon)
    img.alpha_composite(cell, (x0, 0))
    return True


def _draw_glyph_cell(img, ch, color, scale, cw, chh, font_path):
    """字体兜底：把字形画进一个格子里。"""
    S = 4
    f = ImageFont.truetype(font_path, int(round(16 * scale * S)))
    cell = Image.new("RGBA", (cw, chh), (0, 0, 0, 0))
    gd = ImageDraw.Draw(cell)
    b = gd.textbbox((0, 0), ch, font=f)
    gw, gh = b[2] - b[0], b[3] - b[1]
    gd.text(((cw - gw) / 2 - b[0], (chh - gh) / 2 - b[1]), ch, font=f,
            fill=tuple(color) + (255,))
    img.alpha_composite(cell.filter(ImageFilter.MaxFilter(3)))


def _action_bar_png(pinned, done, hover, disabled, scale) -> str:
    """三个图标按钮装在一个胶囊容器里（苹果工具栏那种分组）。"""
    S = 4
    cell = int(round(34 * scale * S))
    h = int(round(26 * scale * S))
    W = cell * 3
    r = h // 2

    img = Image.new("RGBA", (W, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # 容器
    d.rounded_rectangle([0, 0, W - 1, h - 1], radius=r, fill=(255, 255, 255, 12))
    d.rounded_rectangle([0, 0, W - 1, h - 1], radius=r,
                        outline=(255, 255, 255, 16), width=max(1, S // 2))

    font_path = _icon_font()
    names = ("pin", "check" if done else "copy", "x")

    for i, name in enumerate(names):
        x0 = i * cell
        # 悬停/激活底色
        if pinned and i == 0:
            d.rounded_rectangle([x0 + 2, 2, x0 + cell - 3, h - 3], radius=(h - 4) // 2,
                                fill=(10, 132, 255, 46))
        elif done and i == 1:
            d.rounded_rectangle([x0 + 2, 2, x0 + cell - 3, h - 3], radius=(h - 4) // 2,
                                fill=(10, 132, 255, 42))
        elif hover == i:
            d.rounded_rectangle([x0 + 2, 2, x0 + cell - 3, h - 3], radius=(h - 4) // 2,
                                fill=(255, 255, 255, 26))

        if name == "pin":
            color = T.ACCENT if pinned else (T.TEXT if hover == i else T.DIM)
        elif name == "check":
            color = T.ACCENT
        elif name == "copy":
            color = "#4A4A4E" if disabled else (T.TEXT if hover == i else T.DIM)
        else:
            color = T.TEXT if hover == i else T.DIM

        # 优先用 Lucide 的 PNG；没有就用系统图标字体兜底
        if not _paste_icon(img, name, _hex_rgb(color), scale, cell, h, x0):
            ch = _ICON_GLYPHS.get({"x": "close", "pin": "pin_on" if pinned else "pin"}.get(name, name))
            if ch and font_path:
                sub = Image.new("RGBA", (cell, h), (0, 0, 0, 0))
                _draw_glyph_cell(sub, ch, _hex_rgb(color), scale, cell, h, font_path)
                img.alpha_composite(sub, (x0, 0))

    out = img.resize((W // S, h // S), Image.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


class ActionBar:
    """钉住 / 复制 / 关闭 三合一的分组按钮。"""

    def __init__(self, parent, ov, on_pin, on_copy, on_close):
        self.o = ov
        self.on = (on_pin, on_copy, on_close)
        self.pinned = False
        self.done = False
        self.disabled = False
        self.hover = None
        self._cache = {}
        w = ov.px(34 * 3)
        self.widget = tk.Label(parent, bg=T.BG, bd=0, cursor="hand2")
        self.widget.configure(image=self._img())
        self.widget.bind("<Motion>", self._motion)
        self.widget.bind("<Leave>", self._leave)
        self.widget.bind("<Button-1>", self._click)

    def _cell_w(self):
        return max(1, self.widget.winfo_width() // 3 or self.o.px(34))

    def _idx_at(self, x):
        return min(2, max(0, int(x // self._cell_w())))

    def _motion(self, e):
        i = self._idx_at(e.x)
        if i != self.hover:
            self.hover = i
            self.widget.configure(image=self._img())

    def _leave(self, _):
        if self.hover is not None:
            self.hover = None
            self.widget.configure(image=self._img())

    def _click(self, e):
        self.on[self._idx_at(e.x)]()

    def _img(self):
        key = (self.pinned, self.done, self.hover, self.disabled)
        if key not in self._cache:
            self._cache[key] = tk.PhotoImage(data=_action_bar_png(
                self.pinned, self.done, self.hover, self.disabled, self.o.s))
        return self._cache[key]

    def refresh(self):
        self.widget.configure(image=self._img())

    def set_pinned(self, v):
        self.pinned = bool(v)
        self.refresh()

    def set_done(self, v):
        self.done = bool(v)
        self.refresh()

    def set_disabled(self, v):
        self.disabled = bool(v)
        self.refresh()


class ImageChip:
    """一个图片胶囊按钮，支持多状态（normal / hover / on），点击回调。"""

    def __init__(self, parent, bg, text, states, px=13, pad_x=15, height=36,
                 radius=10, bold=False, on_click=None):
        self.states = {}
        for name, (fill, fg) in states.items():
            self.states[name] = tk.PhotoImage(
                data=_chip_png(text, px, fill, fg, radius, pad_x, height, bold))
        self.current = "normal" if "normal" in self.states else next(iter(self.states))
        self.widget = tk.Label(parent, image=self.states[self.current], bd=0,
                               bg=bg, cursor="hand2" if on_click else "")
        self.on_click = on_click
        if on_click:
            self.widget.bind("<Button-1>", lambda e: on_click())
        if "hover" in self.states:
            self.widget.bind("<Enter>", lambda e: self._hover(True))
            self.widget.bind("<Leave>", lambda e: self._hover(False))
        self._hovering = False

    def _hover(self, on):
        self._hovering = on
        if on and "hover" in self.states:
            self.widget.configure(image=self.states["hover"])
        else:
            self.widget.configure(image=self.states[self.current])

    def set(self, name):
        self.current = name
        self.widget.configure(image=self.states[name])
class Overlay:
    """所有浮窗的宿主，由主程序驱动。"""

    def __init__(self, root: tk.Tk, cfg: dict):
        self.root = root
        self.cfg = cfg
        self.s = sys_win.dpi_scale()
        try:
            self.family = pick_family()
        except Exception:
            self.family = "Segoe UI"

        here = os.path.dirname(os.path.abspath(__file__))
        self.icon_path = os.path.join(here, "assets", "huaci.ico")
        self.logo_path = os.path.join(here, "assets", "logo.png")

        self.on_bubble_click = None
        self.on_swap = None          # 由主程序赋值：点击语言对时换向重翻
        self._bubble = None
        self._panel = None
        self._toast = None
        self._toast_job = None
        self._fonts = {}
        self.bubble_rect = None
        self.panel_rect = None

    # ------------------------------------------------------------ 工具
    def px(self, v: float) -> int:
        return int(round(v * self.s))

    def font(self, px: float, bold: bool = False):
        return (self.family, -self.px(px), "bold" if bold else "normal")

    def tkfont(self, px: float) -> tkfont.Font:
        key = round(px, 1)
        if key not in self._fonts:
            self._fonts[key] = tkfont.Font(family=self.family, size=-self.px(px))
        return self._fonts[key]

    def apply_icon(self, win: tk.Misc) -> None:
        try:
            if self.icon_path and os.path.exists(self.icon_path):
                win.iconbitmap(self.icon_path)
        except Exception:
            pass

    def _noactivate(self, win: tk.Toplevel):
        win.update_idletasks()
        hwnd = _hwnd(win)
        if hwnd:
            sys_win.make_noactivate(hwnd)
        return hwnd

    def _prepare_noactivate(self, win: tk.Toplevel) -> None:
        """在窗口第一次显示之前就设好 WS_EX_NOACTIVATE。

        只在上屏之后设置是不够的：窗口映射的那一瞬间就会抢走前台焦点，源程序的
        选区随之失效，紧接着发的 Ctrl+C 也会打到我们自己的窗口上。
        """
        try:
            h = win.winfo_id()                       # 创建原生窗口，但还不显示
            for hwnd in (h, sys_win.user32.GetParent(h)):
                if hwnd:
                    sys_win.make_noactivate(hwnd)
        except Exception:
            pass

    # ------------------------------------------------------------ 小圆点
    def show_bubble(self, x: int, y: int):
        """划词后的小气泡：分层窗口（逐像素透明），边缘是平滑的。"""
        self.hide_bubble()
        style = self.cfg.get("bubble_style", "pill_light")
        img, pad, cw, ch = bubble.render(style, self.s)
        l, t, r, b = sys_win.work_area(x, y)
        bx = min(max(l + 4, x + self.px(10)), max(l + 4, r - cw - 4))
        by = min(max(t + 4, y + self.px(14)), max(t + 4, b - ch - 4))
        if self._bubble is None:
            self._bubble = bubble.Bubble()
        self._bubble.show(img, pad, bx, by)
        self.bubble_rect = (bx, by, bx + cw, by + ch)

    def _bubble_clicked(self):
        cb = self.on_bubble_click
        self.hide_bubble()
        if cb:
            cb()

    def hide_bubble(self):
        self.bubble_rect = None
        if self._bubble is not None:
            try:
                self._bubble.hide()
            except Exception:
                pass

    def bubble_visible(self) -> bool:
        return self.bubble_rect is not None

    # ------------------------------------------------------------ 翻译面板
    def show_loading(self, x: int, y: int, src_hint: str = "", target: str = "zh-CN"):
        p = self._ensure_panel()
        p.render_loading(x, y, src_hint, target)
        self.panel_rect = p.rect

    def show_result(self, x: int, y: int, result: dict, original: str):
        p = self._ensure_panel()
        p.render_result(x, y, result, original)
        self.panel_rect = p.rect

    def show_error(self, x: int, y: int, msg: str):
        p = self._ensure_panel()
        p.render_error(x, y, msg)
        self.panel_rect = p.rect

    def hide_panel(self):
        self.panel_rect = None
        if self._panel is not None:
            try:
                self._panel.hide()
            except Exception:
                pass
        self._panel = None

    def panel_visible(self) -> bool:
        return self._panel is not None

    def panel_pinned(self) -> bool:
        return bool(self._panel is not None and self._panel.pinned)

    def _ensure_panel(self):
        if self._panel is None:
            self._panel = _Panel(self)
        return self._panel

    # ------------------------------------------------------------ 提示条
    def toast(self, text: str, ms: int = 1800, color: str = None):
        self._kill_toast()
        x, y = sys_win.cursor_pos()
        l, t, r, b = sys_win.work_area(x, y)

        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        self._prepare_noactivate(win)
        win.configure(bg=T.SURFACE)
        lbl = tk.Label(win, text=text, bg=T.SURFACE, fg=color or T.TEXT,
                       font=self.font(12.5), padx=self.px(18), pady=self.px(11))
        lbl.pack(fill="both", expand=True)
        win.update_idletasks()
        w = max(self.px(260), win.winfo_reqwidth())
        h = win.winfo_reqheight()
        wx = (l + r) // 2 - w // 2
        wy = b - h - self.px(64)
        win.geometry(f"{w}x{h}+{wx}+{wy}")
        hwnd = self._noactivate(win)
        if hwnd:
            sys_win.set_region_round(hwnd, w, h, self.px(12))
        try:
            win.attributes("-alpha", 0.0)
        except Exception:
            pass
        self._fade(win, 0.0, 0.97, steps=6)
        self._toast = win
        self._toast_job = self.root.after(
            ms, lambda: self._fade(win, 0.97, 0.0, steps=8, destroy=self._clear_toast))

    def _clear_toast(self):
        if self._toast is not None:
            try:
                self._toast.destroy()
            except Exception:
                pass
        self._toast = None
        self._toast_job = None

    def _kill_toast(self):
        if self._toast_job:
            try:
                self.root.after_cancel(self._toast_job)
            except Exception:
                pass
            self._toast_job = None
        self._clear_toast()

    def _fade(self, win, a0, a1, steps=6, destroy=None):
        if not win.winfo_exists():
            return

        def step(i):
            if not win.winfo_exists():
                return
            a = a0 + (a1 - a0) * (i / max(1, steps))
            try:
                win.attributes("-alpha", max(0.0, min(1.0, a)))
            except Exception:
                pass
            if i < steps:
                self.root.after(14, lambda: step(i + 1))
            elif destroy:
                destroy()

        step(0)


# ------------------------------------------------------------------ 面板
class _Panel:
    """翻译结果面板。"""

    MAX_LINES = 16          # 兜底上限（屏幕很矮时用）

    def __init__(self, ov: Overlay):
        self.o = ov
        self.rect = None
        self.pinned = False          # 钉住后，点别处不会自动关
        self._spinner_job = None
        self._spin = 0
        self._drag = None
        self._full_text = ""
        self._last = None            # (x, y, 原文, 目标语言) 用于一键换向

        self.width = ov.px(ov.cfg.get("panel_width", 460))
        self.pad = ov.px(18)
        self.bar_w = ov.px(2)
        self.gap = ov.px(12)
        self.avail_trans = self.width - 2 * self.pad - 2 - self.bar_w - self.gap * 2
        self.avail_orig = self.width - 2 * self.pad - 2

        win = tk.Toplevel(ov.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        ov._prepare_noactivate(win)
        win.configure(bg=T.BG)
        self.win = win

        self.shell = tk.Frame(win, bg=T.BG, highlightthickness=1,
                              highlightbackground=T.HAIR, bd=0)
        self.shell.pack(fill="both", expand=True)

        self.body = tk.Frame(self.shell, bg=T.BG)
        self.body.pack(fill="both", expand=True, padx=self.pad, pady=ov.px(14))

        # 头部：语言对 + 钉住 / 复制 / 关闭
        self.head = tk.Frame(self.body, bg=T.BG)
        self.head.pack(fill="x")
        self.meta = tk.Label(self.head, text="", bg=T.BG, fg=T.FAINT,
                             font=ov.font(F_META), anchor="w")
        self.meta.pack(side="left")
        self._swap_imgs = {}
        self.swap_hint = tk.Label(self.head, image=self._swap_img(T.FAINT), bg=T.BG,
                                  cursor="hand2", padx=ov.px(7))
        self.swap_hint.pack(side="left")
        self.swap_hint.bind("<Button-1>", self._swap_direction)
        self.swap_hint.bind("<Enter>", lambda e: self.swap_hint.configure(
            image=self._swap_img(T.TEXT)))
        self.swap_hint.bind("<Leave>", lambda e: self.swap_hint.configure(
            image=self._swap_img(T.FAINT)))

        self.actions = ActionBar(self.head, ov, self.toggle_pin,
                                 self._copy, self.o.hide_panel)
        self.actions.widget.pack(side="right")

        # 头部下面一道极细的分隔线
        self.hair = tk.Frame(self.body, bg=T.HAIR, height=1)
        self.hair.pack(fill="x", pady=(ov.px(11), 0))

        # 译文：左边一道 2px 的强调竖线
        self.trans_row = tk.Frame(self.body, bg=T.BG)
        self.trans_row.pack(fill="x", pady=(ov.px(12), 0))
        self.bar = tk.Frame(self.trans_row, bg=T.ACCENT, width=self.bar_w)
        self.bar.pack(side="left", fill="y")
        self.trans = tk.Text(self.trans_row, bg=T.BG, fg=T.TEXT, bd=0,
                             highlightthickness=0, wrap="none", height=1,
                             state="disabled", cursor="arrow",
                             font=ov.font(F_TRANS), padx=self.gap, pady=0,
                             spacing1=0, spacing2=ov.px(3), spacing3=0,
                             insertwidth=0,
                             selectbackground=T.SELECT,
                             inactiveselectbackground=T.SELECT)
        self.trans.pack(side="left", fill="x", expand=True)
        self.trans_scrollable = False
        self.trans.bind("<MouseWheel>", self._wheel)
        self.win.bind("<MouseWheel>", self._wheel)

        # 原文（小字、灰）
        self.orig = tk.Label(self.body, text="", bg=T.BG, fg=T.DIM, anchor="w",
                             justify="left", font=ov.font(F_ORIG))

        # 底部：左边是这次的信息，右边是今天的累计用量
        self.foot = tk.Frame(self.body, bg=T.BG)
        self.foot_l = tk.Label(self.foot, text="", bg=T.BG, fg=T.FAINT,
                               font=ov.font(F_FOOT), anchor="w")
        self.foot_l.pack(side="left")
        self.foot_r = tk.Label(self.foot, text="", bg=T.BG, fg=T.FAINT,
                               font=ov.font(F_FOOT), anchor="e")
        self.foot_r.pack(side="right")

        for w in (self.head, self.meta):
            w.bind("<ButtonPress-1>", self._start_drag)
            w.bind("<B1-Motion>", self._do_drag)

        self.orig.pack_forget()
        self.foot.pack_forget()

    # -- 小组件 ----------------------------------------------------
    def _btn(self, parent, text, cmd):
        b = tk.Label(parent, text=text, bg=T.BG, fg=T.FAINT,
                     font=self.o.font(F_META), padx=self.o.px(8), pady=self.o.px(2),
                     cursor="hand2")
        b.bind("<Button-1>", lambda e: cmd())
        b.bind("<Enter>", lambda e: b.configure(fg=T.TEXT, bg=T.BG_SOFT))
        b.bind("<Leave>", lambda e: b.configure(fg=T.FAINT, bg=T.BG))
        return b

    def _swap_img(self, color):
        if color not in self._swap_imgs:
            icon = _icon_image("swap", _hex_rgb(color), int(round(13 * self.o.s)))
            if icon is None:
                return ""
            buf = io.BytesIO()
            icon.save(buf, "PNG")
            self._swap_imgs[color] = tk.PhotoImage(
                data=base64.b64encode(buf.getvalue()).decode())
        return self._swap_imgs[color]

    # -- 换向 ------------------------------------------------------
    def _swap_direction(self, _e=None):
        """点语言对：用反方向再翻一次（日语被当成中文时最有用）。"""
        if not self._last or self.o.on_swap is None:
            return
        x, y, text, target = self._last
        self.o.on_swap(x, y, text, target)

    # -- 钉住 / 复制 -----------------------------------------------
    def toggle_pin(self):
        self.pinned = not self.pinned
        self.actions.set_pinned(self.pinned)

    def _paint_copy(self, hover=False, done=False, disabled=False):
        self.actions.set_disabled(disabled)
        self.actions.set_done(done)

    def _start_drag(self, e):
        self._drag = (e.x_root, e.y_root, self.win.winfo_x(), self.win.winfo_y())

    def _do_drag(self, e):
        if not self._drag:
            return
        x0, y0, wx, wy = self._drag
        nx, ny = wx + e.x_root - x0, wy + e.y_root - y0
        self.win.geometry(f"+{nx}+{ny}")
        w, h = self.win.winfo_width(), self.win.winfo_height()
        self.rect = (nx, ny, nx + w, ny + h)

    def _show_orig(self, on: bool):
        if on:
            self.orig.pack(fill="x", pady=(self.o.px(10), 0))
        else:
            self.orig.pack_forget()

    def _show_foot(self, on: bool):
        if on:
            self.foot.pack(fill="x", pady=(self.o.px(12), 0))
        else:
            self.foot.pack_forget()

    # -- 内容 ------------------------------------------------------
    def _max_lines(self) -> int:
        """屏幕高度的 58% 能放多少行——不同分辨率的机器自动适配。"""
        try:
            _, t, _, b = sys_win.work_area(*sys_win.cursor_pos())
            line_h = (self.o.tkfont(F_TRANS).metrics("linespace")
                      + self.o.px(3)) or 24
            return max(8, min(40, int(((b - t) * 0.58) // line_h)))
        except Exception:
            return self.MAX_LINES

    def _set_trans(self, text: str, keep_full: bool = True) -> bool:
        """整段折行后塞进 Text；超出可视高度就让滚轮滚，不再截断。"""
        lines, _ = wrap_text(text, self.o.tkfont(F_TRANS), self.avail_trans, None)
        cap = self._max_lines()
        show = lines[:cap]
        self.trans.configure(state="normal", fg=T.TEXT)
        self.trans.delete("1.0", "end")
        self.trans.insert("1.0", "\n".join(show))
        self.trans.configure(state="disabled", height=max(1, len(show)))
        self.trans_scrollable = len(lines) > cap
        if keep_full:
            self._full_text = text
        return self.trans_scrollable

    def _wheel(self, e):
        if not self.trans_scrollable:
            return "break"
        try:
            self.trans.yview_scroll(int(-1 * (e.delta / 120)), "units")
        except Exception:
            pass
        return "break"

    def _set_orig(self, text: str):
        lines, _ = wrap_text(text, self.o.tkfont(F_ORIG), self.avail_orig, 3)
        self.orig.configure(text="\n".join(lines))

    def _stop_spin(self):
        if self._spinner_job:
            try:
                self.o.root.after_cancel(self._spinner_job)
            except Exception:
                pass
            self._spinner_job = None

    def _spin_tick(self, base: str):
        frames = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
        if self.win is None or not self.win.winfo_exists():
            return
        self.meta.configure(text=f"{frames[self._spin % len(frames)]} {base}")
        self._spin += 1
        self._spinner_job = self.o.root.after(90, lambda: self._spin_tick(base))

    def render_loading(self, x, y, src_hint, target):
        from translate import LANG_NAME
        self._stop_spin()
        self._full_text = ""
        self._last = None            # (x, y, 原文, 目标语言) 用于一键换向
        self.bar.configure(bg=T.FAINT)
        self._set_trans("正在翻译…", keep_full=False)
        self.trans.configure(fg=T.DIM)
        self._show_orig(False)
        self._show_foot(False)
        self._paint_copy(disabled=True)
        pair = f"{LANG_NAME.get(src_hint or '', src_hint or '自动识别')} → {LANG_NAME.get(target, target)}"
        self.meta.configure(text=pair)
        self._spin_tick(pair)
        self._settle(x, y)

    def render_result(self, x, y, result: dict, original: str):
        from translate import LANG_NAME
        self._stop_spin()
        src = result.get("src") or ""
        src_show = LANG_NAME.get(src, (src or "自动").upper())
        tgt = LANG_NAME.get(result.get("target", "zh-CN"), result.get("target", ""))
        engine = {"google": "Google", "llm": "AI", "mymemory": "MyMemory",
                  "vision": "视觉模型"}.get(
            result.get("provider", ""), result.get("provider", ""))

        self._last = (x, y, original, result.get("target", "zh-CN"))
        self.meta.configure(text=f"{src_show} → {tgt}")
        self.bar.configure(bg=T.ACCENT)
        body = (result.get("text") or "").strip() or "（空）"
        cut = self._set_trans(body)

        o = " ".join((original or "").split())
        self._set_orig(o)
        self._show_orig(True)

        if engine == "AI":
            model = ((self.o.cfg.get("llm") or {}).get("model") or "AI").lower()
            engine = "DeepSeek" if "deepseek" in model else model
        bits = [engine]
        usage = result.get("usage") or {}
        tok = usage.get("total")
        if tok:
            bits.append(f"{int(tok):,} tokens")
        ms = result.get("elapsed")
        if isinstance(ms, (int, float)):
            bits.append(f"{ms:.2f}s")
        if cut:
            bits.append("滚轮查看全部")
        if result.get("truncated"):
            bits.append("原文过长")
        if result.get("same"):
            bits.append("译文≈原文")
        self.foot_l.configure(text=" · ".join(bits) + "   Esc 关闭")
        today = result.get("today")
        self.foot_r.configure(text=f"今日 {int(today):,}" if today else "")
        self._show_foot(True)
        self._paint_copy()
        self._settle(x, y)

    def render_error(self, x, y, msg: str):
        self._stop_spin()
        self.meta.configure(text="出错了")
        self.bar.configure(bg=T.DANGER)
        self._full_text = ""
        self._last = None            # (x, y, 原文, 目标语言) 用于一键换向
        cut = self._set_trans(msg, keep_full=False)
        self.trans.configure(fg=T.DANGER)
        self._show_orig(False)
        self.foot_l.configure(text="Esc 关闭")
        self.foot_r.configure(text="")
        self._show_foot(True)
        self._paint_copy(disabled=True)
        self._settle(x, y)

    def _copy(self):
        try:
            text = self._full_text.strip()
            if not text:
                return
            sys_win.set_clipboard_text(text)
            self.actions.set_done(True)
            self.o.root.after(
                1300, lambda: self.actions.set_done(False)
                if self.win is not None and self.win.winfo_exists() else None)
        except Exception:
            pass

    # -- 布局与位置 ------------------------------------------------
    def _settle(self, x, y):
        win = self.win
        w = self.width
        win.update_idletasks()
        h = self.shell.winfo_reqheight()

        l, t, r, b = sys_win.work_area(x, y)
        gap = self.o.px(6)
        px = x + self.o.px(6)
        py = y + gap
        if px + w > r - self.o.px(8):
            px = r - w - self.o.px(8)
        if py + h > b - self.o.px(8):
            py = y - h - gap - self.o.px(10)
        px = max(l + self.o.px(8), px)
        py = max(t + self.o.px(8), py)

        win.geometry(f"{w}x{h}+{int(px)}+{int(py)}")
        win.update_idletasks()
        hwnd = _hwnd(win)
        if hwnd:
            sys_win.make_noactivate(hwnd)
            sys_win.set_region_round(hwnd, w, h, self.o.px(16))
        self.rect = (int(px), int(py), int(px) + w, int(py) + h)
        try:
            alpha = float(win.attributes("-alpha"))
        except Exception:
            alpha = 0.0
        if alpha < 0.9:
            try:
                win.attributes("-alpha", 0.0)
            except Exception:
                pass
            self.o._fade(win, 0.0, 0.98, steps=5)

    def hide(self):
        self._stop_spin()
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
        self.win = None


# ------------------------------------------------------------------ 设置窗口
VERSION = "1.5.0"


def open_settings(root: tk.Tk, ov: Overlay, cfg: dict, on_saved, on_quit=None):
    """正常窗口（可获取焦点、能输入 Key）。"""
    s = ov.px
    W = s(560)

    win = tk.Toplevel(root)
    win.title("划词译 · 设置")
    win.configure(bg=T.BG)
    win.resizable(False, False)
    win.attributes("-topmost", True)
    ov.apply_icon(win)

    pad = tk.Frame(win, bg=T.BG, padx=s(30), pady=s(26))
    pad.pack(fill="both", expand=True)

    # ---------------- 头部
    head = tk.Frame(pad, bg=T.BG)
    head.pack(fill="x")
    try:
        img = tk.PhotoImage(file=ov.logo_path)
        logo = tk.Label(head, image=img, bg=T.BG, bd=0)
        logo.image = img
        logo.pack(side="left", padx=(0, s(16)))
    except Exception:
        pass

    titles = tk.Frame(head, bg=T.BG)
    titles.pack(side="left", anchor="w")
    tk.Label(titles, text="划词译", bg=T.BG, fg=T.TEXT,
             font=ov.font(23, bold=True)).pack(anchor="w")
    tk.Label(titles, text="选中文字点小气泡 · Ctrl+Shift+T 直翻 · Ctrl+Alt+S 截屏翻译",
             bg=T.BG, fg=T.FAINT, font=ov.font(11.5)).pack(anchor="w", pady=(s(4), 0))

    def hr(pady=18):
        tk.Frame(pad, bg=T.HAIR, height=1).pack(fill="x", pady=(s(pady), s(pady)))

    def section(title):
        tk.Label(pad, text=title, bg=T.BG, fg=T.DIM,
                 font=ov.font(12)).pack(anchor="w", pady=(s(16), s(10)))
        holder = tk.Frame(pad, bg=T.BG)
        holder.pack(fill="x")
        return holder

    state = {"provider": cfg.get("provider", "google"),
             "ocr_mode": cfg.get("ocr_mode", "ocr"),
             "target": cfg.get("target", "zh-CN"),
             "bubble": bool(cfg.get("bubble", True)),
             "auto_swap": bool(cfg.get("auto_swap", True))}

    def segmented(parent, options, current, on_pick):
        bar = tk.Frame(parent, bg=T.BG)
        bar.pack(fill="x")
        chips = {}

        def pick(key):
            for k, c in chips.items():
                c.set("on" if k == key else "normal")
            on_pick(key)

        for key, label in options:
            c = ImageChip(bar, T.BG, label,
                          {"normal": (None, T.DIM),
                           "hover": (T.SURFACE, T.TEXT),
                           "on": (T.SELECT, T.TEXT)},
                          px=13, pad_x=15, height=36, radius=10,
                          on_click=lambda k=key: pick(k))
            c.widget.pack(side="left", padx=(0, s(8)))
            chips[key] = c
        pick(current)

    row = section("翻译引擎")
    segmented(row, [("google", "Google（免密钥）"), ("llm", "AI / DeepSeek"),
                    ("mymemory", "MyMemory")],
              state["provider"], lambda k: state.update(provider=k))

    row = section("译成")
    segmented(row, [("zh-CN", "简体中文"), ("en", "English"),
                    ("ja", "日本語"), ("ko", "한국어")],
              state["target"], lambda k: state.update(target=k))

    row = section("截屏翻译（Ctrl+Alt+S）")
    segmented(row, [("ocr", "本地 OCR"), ("vision", "视觉模型")],
              state["ocr_mode"], lambda k: state.update(ocr_mode=k))

    row = section("行为")

    def toggle(text, key):
        line = tk.Frame(row, bg=T.BG)
        line.pack(fill="x", pady=(s(7), 0))
        lbl = tk.Label(line, text=text, bg=T.BG, fg=T.DIM, font=ov.font(13))
        lbl.pack(side="left")
        btn = tk.Label(line, bd=0, bg=T.BG, cursor="hand2")
        btn.pack(side="right")
        cache = {}

        def render():
            on = state[key]
            txt = "开" if on else "关"
            fill, fg = (T.SELECT, T.TEXT) if on else (T.SURFACE, T.FAINT)
            img = cache.get(txt)
            if img is None:
                img = tk.PhotoImage(data=_chip_png(txt, 11.5, fill, fg, 9, 13, 28))
                cache[txt] = img
            btn.configure(image=img)
            btn.image = img

        def flip(_=None):
            state[key] = not state[key]
            render()

        btn.bind("<Button-1>", flip)
        lbl.bind("<Button-1>", flip)
        render()

    toggle("划词后显示小气泡", "bubble")
    toggle("选中中文自动翻成英文", "auto_swap")

    hr(16)

    tk.Label(pad, text="AI 接口（选 AI / DeepSeek 时生效；OpenAI 兼容格式都行）",
             bg=T.BG, fg=T.DIM, font=ov.font(12)).pack(anchor="w", pady=(0, s(4)))

    llm = cfg.get("llm", {})

    def entry(label, value, show=None):
        tk.Label(pad, text=label, bg=T.BG, fg=T.FAINT,
                 font=ov.font(11)).pack(anchor="w", pady=(s(11), s(5)))
        e = tk.Entry(pad, bg=T.SURFACE, fg=T.TEXT, insertbackground=T.TEXT,
                     relief="flat", bd=0, highlightthickness=1,
                     highlightbackground=T.HAIR, highlightcolor=T.ACCENT,
                     font=ov.font(13), show=show or "")
        e.insert(0, value or "")
        e.pack(fill="x", ipady=s(7))
        return e

    tk.Label(pad, text="视觉模型（选「视觉模型」时生效；OpenAI 兼容的多模态接口）",
             bg=T.BG, fg=T.DIM, font=ov.font(12)).pack(anchor="w", pady=(s(18), s(4)))
    vis = cfg.get("vision", {})
    v_key = entry("视觉模型 API Key", vis.get("api_key", ""), show="•")
    v_base = entry("视觉模型接口地址", vis.get("base_url", "https://api.openai.com/v1"))
    v_model = entry("视觉模型名称", vis.get("model", "gpt-4o-mini"))

    tk.Label(pad, text="AI 接口", bg=T.BG, fg=T.DIM,
             font=ov.font(12)).pack(anchor="w", pady=(s(18), s(4)))
    e_key = entry("API Key", llm.get("api_key", ""), show="•")
    e_base = entry("接口地址", llm.get("base_url", "https://api.deepseek.com"))
    e_model = entry("模型", llm.get("model", "deepseek-chat"))

    # ---------------- 底部
    hr(18)
    bar = tk.Frame(pad, bg=T.BG)
    bar.pack(fill="x")

    def save():
        cfg["provider"] = state["provider"]
        cfg["target"] = state["target"]
        cfg["bubble"] = state["bubble"]
        cfg["auto_swap"] = state["auto_swap"]
        cfg["ocr_mode"] = state["ocr_mode"]
        cfg["vision"] = {"api_key": v_key.get().strip(),
                         "base_url": v_base.get().strip() or "https://api.openai.com/v1",
                         "model": v_model.get().strip() or "gpt-4o-mini"}
        cfg["llm"] = {"api_key": e_key.get().strip(),
                      "base_url": e_base.get().strip() or "https://api.deepseek.com",
                      "model": e_model.get().strip() or "deepseek-chat"}
        on_saved(cfg)
        win.destroy()

    save_chip = ImageChip(bar, T.BG, "保存",
                          {"normal": (T.ACCENT, (255, 255, 255, 255)),
                           "hover": (T.ACCENT_HI, (255, 255, 255, 255))},
                          px=13.5, pad_x=28, height=40, radius=11, bold=True,
                          on_click=save)
    save_chip.widget.pack(side="right")

    cancel = tk.Label(bar, text="关闭", bg=T.BG, fg=T.DIM, font=ov.font(12),
                      padx=s(18), pady=s(11), cursor="hand2")
    cancel.pack(side="right", padx=(0, s(10)))
    cancel.bind("<Button-1>", lambda e: win.destroy())

    if on_quit is not None:
        q = tk.Label(bar, text="退出程序", bg=T.BG, fg=T.FAINT, font=ov.font(11.5),
                     pady=s(11), cursor="hand2")
        q.pack(side="left")
        q.bind("<Button-1>", lambda e: on_quit())
        q.bind("<Enter>", lambda e: q.configure(fg=T.DANGER))
        q.bind("<Leave>", lambda e: q.configure(fg=T.FAINT))

    # ---------------- 尺寸与位置
    win.geometry(f"{W}x{s(900)}")
    win.update_idletasks()
    H = pad.winfo_reqheight()
    l, t, r, b = sys_win.work_area()
    x = (l + r) // 2 - W // 2
    y = max(t + s(30), (t + b) // 2 - H // 2)
    win.geometry(f"{W}x{H}+{x}+{y}")
    win.update_idletasks()

    try:
        import ctypes
        hwnd = _hwnd(win)
        if hwnd:
            v = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(v),
                                                       ctypes.sizeof(v))
    except Exception:
        pass

    win.bind("<Escape>", lambda e: win.destroy())
    win.lift()
    win.focus_force()
    return win
