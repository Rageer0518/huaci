# -*- coding: utf-8 -*-
"""生成 README / 发帖用的演示 GIF：选中 → 气泡 → 面板。

产出 docs/demo.gif（约 700px 宽，循环播放）
"""
import os
import sys
import time
import tkinter as tk

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image, ImageDraw, ImageGrab

import bubble as bubble_mod
import config
import sys_win
import ui

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "docs", "demo.gif")

PX, PY, PW, PH = 300, 300, 940, 340
FPS_MS = 620

TITLE = "The Quiet Machine"
LINES = [
    "The quiet hum of a well tuned machine is easy to ignore",
    "until it stops. Translation should feel the same way:",
    "instant, unobtrusive, always there when you need it.",
]
SAMPLE = " " .join(LINES)
RESULT = {
    "ok": True, "text": "一台调校良好的机器发出的轻微嗡鸣很容易被忽视，直到它停下。",
    "provider": "llm", "src": "auto", "target": "zh-CN", "elapsed": 0.61,
    "usage": {"prompt": 92, "completion": 30, "total": 122}, "today": 1284,
}


def build_page(selected=False):
    win = tk.Toplevel()
    win.overrideredirect(True)
    win.geometry(f"{PW}x{PH}+{PX}+{PY}")
    win.attributes("-topmost", True)
    win.configure(bg="#FFFFFF")
    cv = tk.Canvas(win, width=PW, height=PH, bg="#FFFFFF", highlightthickness=0, bd=0)
    cv.pack()
    cv.create_text(44, 46, text=TITLE, anchor="w", font=("Georgia", 20, "bold"),
                   fill="#1A1A1A")
    cv.create_text(44, 74, text="A short note on tooling that disappears.",
                   anchor="w", font=("Georgia", 10), fill="#6B6B6B")
    yy = 116
    for line in LINES:
        if selected and yy == 116:
            cv.create_rectangle(42, yy - 11, 42 + 660, yy + 11, fill="#2F6FEB", outline="")
            cv.create_text(44, yy, text=line, anchor="w", font=("Georgia", 13),
                           fill="#FFFFFF")
        else:
            cv.create_text(44, yy, text=line, anchor="w", font=("Georgia", 13),
                           fill="#1A1A1A")
        yy += 30
    win.update()
    return win


def grab():
    time.sleep(0.42)
    img = ImageGrab.grab(all_screens=True).crop((PX, PY, PX + PW, PY + PH)).convert("RGB")
    return img.resize((760, int(PH * 760 / PW)), Image.LANCZOS)


def draw_cursor(img, x, y):
    """在图上画一个箭头指针，提示"用户点了这里"。"""
    scale = img.size[0] / PW
    cx, cy = int(x * scale), int(y * scale)
    pts = [(0, 0), (0, 17), (4, 13), (7, 20), (10, 19), (7, 12), (12, 12)]
    poly = [(cx + px, cy + py) for px, py in pts]
    d = ImageDraw.Draw(img)
    d.polygon(poly, fill="#FFFFFF", outline="#1A1A1A")
    return img


def main():
    sys_win.set_dpi_aware()
    root = tk.Tk()
    root.withdraw()
    cfg = config.load()
    ov = ui.Overlay(root, cfg)
    root.update()

    frames = []

    page = build_page(selected=False)
    root.update()
    frames.append(grab())                      # 1. 普通网页
    page.destroy()

    page = build_page(selected=True)
    root.update()
    frames.append(grab())                      # 2. 划词选中

    img, pad, cw, ch = bubble_mod.render("pill_light", sys_win.dpi_scale())
    ov._bubble = bubble_mod.Bubble()
    bx, by = PX + 470, PY + 118   # 贴着选中行
    ov._bubble.show(img, pad, bx, by)
    ov.bubble_rect = (bx, by, bx + cw, by + ch)
    f = grab()                                 # 3. 气泡出现
    frames.append(draw_cursor(f, bx + cw // 2 - 8, by + ch // 2 - 4))

    ov.hide_bubble()
    ov.show_result(bx, by, RESULT, SAMPLE)
    root.update()
    frames.append(grab())                      # 4. 面板
    frames.append(frames[-1])                  # 5. 定格
    frames.append(frames[-1])                  # 6. 定格更久

    root.destroy()

    frames[0].save(OUT, save_all=True, append_images=frames[1:],
                   duration=[900, 850, 950, 1300, 1200, 1500], loop=0, optimize=False)
    size = os.path.getsize(OUT)
    print(f"saved {OUT} {frames[0].size} {size/1024:.0f} KB, {len(frames)} 帧")


if __name__ == "__main__":
    main()
