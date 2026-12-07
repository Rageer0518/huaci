# -*- coding: utf-8 -*-
"""框选截图：先把整屏拍下来，再在冻结的画面上拖框。

为什么要先拍：早期版本是"先蒙一层半透明灰罩，拖完再实时截图"，只要蒙层还没完全消失
就会被一起拍进去，OCR 直接读不出字。现在改成先抓一张"冻结帧"，框选期间屏幕怎么变
都无所谓，裁剪永远基于这张图——也不会再把 UI 拍进去。
"""
from __future__ import annotations

import base64
import io
import os
import tempfile

import tkinter as tk

from PIL import Image, ImageDraw, ImageGrab

import sys_win


def _photo(img: Image.Image) -> tk.PhotoImage:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return tk.PhotoImage(data=base64.b64encode(buf.getvalue()).decode())


def save_temp(img) -> str:
    path = os.path.join(tempfile.gettempdir(), "huaci_ocr.png")
    img.save(path)
    return path


class RegionCapture:
    """全屏框选。on_done(img or None)，img 是框住的那块图（已裁剪）。"""

    def __init__(self, root: tk.Tk, on_done):
        self.root = root
        self.on_done = on_done
        self.win = None
        self._start = None
        self._shot = None
        self._origin = (0, 0)

    def start(self):
        vx, vy, vw, vh = sys_win.virtual_screen()

        # 1) 先冻结画面（此时还没有任何遮挡）
        try:
            shot = ImageGrab.grab(all_screens=True)
        except Exception as e:
            self.on_done(None, f"截图失败：{e}")
            return
        if shot.size != (vw, vh):
            # 高 DPI 或多显示器时按比例对齐
            shot = shot.resize((vw, vh), Image.LANCZOS)
        self._shot = shot
        self._origin = (vx, vy)

        # 2) 压暗一档，框选时更清楚
        dim = shot.point(lambda v: int(v * 0.55))

        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.geometry(f"{vw}x{vh}+{vx}+{vy}")
        win.attributes("-topmost", True)
        win.configure(bg="#000000", cursor="crosshair")

        cv = tk.Canvas(win, width=vw, height=vh, bg="#000000",
                       highlightthickness=0, bd=0, cursor="crosshair")
        cv.pack(fill="both", expand=True)

        self._bgs = _photo(dim)
        cv.create_image(0, 0, image=self._bgs, anchor="nw")
        cv.create_text(vw // 2, 40, text="拖动选择要翻译的区域   ·   Esc 取消",
                       fill="#FFFFFF", font=("Microsoft YaHei UI", -22, "bold"))
        self._tip = cv.create_text(0, 0, text="", fill="#FFFFFF", anchor="nw",
                                   font=("Microsoft YaHei UI", -16))
        self._rect = cv.create_rectangle(0, 0, 0, 0, outline="#2F6FEB", width=2)

        cv.bind("<ButtonPress-1>", self._press)
        cv.bind("<B1-Motion>", self._move)
        cv.bind("<ButtonRelease-1>", self._release)
        win.bind("<Escape>", lambda e: self._finish(None))
        # 右键也取消
        cv.bind("<ButtonPress-3>", lambda e: self._finish(None))

        self.win = win
        self.cv = cv
        try:
            win.focus_force()
        except Exception:
            pass
        win.update()
        win.lift()

    # ------------------------------------------------------------ 事件
    def _press(self, e):
        self._start = (e.x, e.y)
        self.cv.coords(self._rect, e.x, e.y, e.x, e.y)

    def _move(self, e):
        if not self._start:
            return
        x0, y0 = self._start
        self.cv.coords(self._rect, x0, y0, e.x, e.y)
        self.cv.coords(self._tip, e.x + 14, e.y + 14)
        self.cv.itemconfigure(self._tip, text=f"{abs(e.x - x0)} × {abs(e.y - y0)}")

    def _release(self, e):
        if not self._start:
            return
        x0, y0 = self._start
        box = (min(x0, e.x), min(y0, e.y), max(x0, e.x), max(y0, e.y))
        if box[2] - box[0] < 8 or box[3] - box[1] < 8:
            self._finish(None)
            return
        try:
            crop = self._shot.crop(box)
        except Exception as ex:
            self._destroy()
            self.on_done(None, f"裁剪失败：{ex}")
            return
        self._destroy()
        self.on_done(crop, None)

    def _finish(self, _):
        self._destroy()
        self.on_done(None, None)

    def _destroy(self):
        try:
            if self.win is not None:
                self.win.destroy()
        except Exception:
            pass
        self.win = None
        self._shot = None
