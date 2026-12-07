# -*- coding: utf-8 -*-
"""框选截图：全屏蒙一层，拖出一个矩形，松手后把那一块交出去。

用于"截屏翻译"——图片、视频、游戏里选不中文字的场景。
"""
from __future__ import annotations

import os
import tempfile
import time

import tkinter as tk

import sys_win


def grab_region(bbox):
    """按屏幕坐标截一块图（支持多显示器）。"""
    from PIL import ImageGrab

    x1, y1, x2, y2 = bbox
    vx, vy, _, _ = sys_win.virtual_screen()
    img = ImageGrab.grab(all_screens=True)
    left, top = x1 - vx, y1 - vy
    right, bottom = x2 - vx, y2 - vy
    w, h = img.size
    left, top = max(0, left), max(0, top)
    right, bottom = min(w, right), min(h, bottom)
    return img.crop((left, top, right, bottom))


def save_temp(img) -> str:
    path = os.path.join(tempfile.gettempdir(), "huaci_ocr.png")
    img.save(path)
    return path


class RegionCapture:
    """全屏框选。on_done(bbox or None)，bbox 是屏幕坐标 (x1, y1, x2, y2)。"""

    def __init__(self, root: tk.Tk, on_done):
        self.root = root
        self.on_done = on_done
        self.win = None
        self._start = None
        self._rect = None

    def start(self):
        vx, vy, vw, vh = sys_win.virtual_screen()

        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.geometry(f"{vw}x{vh}+{vx}+{vy}")
        win.attributes("-topmost", True)
        win.attributes("-alpha", 0.25)
        win.configure(bg="#000000", cursor="crosshair")
        try:
            win.focus_force()
        except Exception:
            pass

        cv = tk.Canvas(win, width=vw, height=vh, bg="#000000",
                       highlightthickness=0, bd=0, cursor="crosshair")
        cv.pack(fill="both", expand=True)

        cv.create_text(vw // 2, 46, text="拖动选择要翻译的区域   ·   Esc 取消",
                       fill="#FFFFFF", font=("Microsoft YaHei UI", -22, "bold"))

        cv.bind("<ButtonPress-1>", self._press)
        cv.bind("<B1-Motion>", self._move)
        cv.bind("<ButtonRelease-1>", self._release)
        win.bind("<Escape>", lambda e: self._finish(None))

        # 框选时在鼠标旁显示尺寸
        self._tip = cv.create_text(0, 0, text="", fill="#FFFFFF", anchor="nw",
                                   font=("Microsoft YaHei UI", -16))
        self.win = win
        self.cv = cv
        self.origin = (vx, vy)

        win.update()
        win.lift()

    # ------------------------------------------------------------ 事件
    def _press(self, e):
        self._start = (e.x_root, e.y_root)
        self._rect = self.cv.create_rectangle(e.x, e.y, e.x, e.y,
                                              outline="#2F6FEB", width=2)

    def _move(self, e):
        if not self._start:
            return
        x0, y0 = self._start
        self.cv.coords(self._rect, x0 - self.origin[0], y0 - self.origin[1], e.x, e.y)
        w, h = abs(e.x_root - x0), abs(e.y_root - y0)
        self.cv.coords(self._tip, e.x + 14, e.y + 14)
        self.cv.itemconfigure(self._tip, text=f"{w} × {h}")

    def _release(self, e):
        if not self._start:
            return
        x0, y0 = self._start
        x1, y1 = e.x_root, e.y_root
        box = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        if box[2] - box[0] < 8 or box[3] - box[1] < 8:
            self._finish(None)
        else:
            self._finish(box)

    def _finish(self, box):
        try:
            self.win.destroy()
        except Exception:
            pass
        self.win = None
        # 等蒙层真的消失，再让调用方截图，否则会把灰罩一起拍进去
        self.root.after(140, lambda: self.on_done(box))
