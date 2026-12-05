# -*- coding: utf-8 -*-
"""生成仓库用的截图（中性背景，不含私人桌面内容）。

产出 docs/screenshot-{bubble,panel,settings,dark}.png
"""
import os
import sys
import time
import tkinter as tk

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image, ImageGrab

import config
import sys_win
import ui

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(HERE, "docs")

TITLE = "The Quiet Machine"
BODY = [
    "The quiet hum of a well tuned machine is easy to ignore until it stops.",
    "Translation should feel the same way: instant, unobtrusive, always there",
    "when you need it, and completely invisible when you do not.",
]
SAMPLE = "Translation should feel the same way: instant, unobtrusive, always there."
RESULT = {
    "ok": True,
    "text": "翻译也该如此：即时而克制，需要时它总在那里，不需要时它完全隐形。",
    "provider": "llm",
    "src": "auto",
    "target": "zh-CN",
    "elapsed": 0.62,
    "usage": {"prompt": 96, "completion": 34, "total": 130},
    "today": 1284,
}


def make_page(x, y, w, h, dark=False, select=False):
    """一块仿真的"网页"，白底或深色底，可选一行高亮选区。"""
    bg = "#1C1C1E" if dark else "#FFFFFF"
    fg = "#F2F2F7" if dark else "#1A1A1A"
    sub = "#AEAEB2" if dark else "#6B6B6B"
    win = tk.Toplevel()
    win.overrideredirect(True)
    win.geometry(f"{w}x{h}+{x}+{y}")
    win.configure(bg=bg)
    win.attributes("-topmost", True)

    cv = tk.Canvas(win, width=w, height=h, bg=bg, highlightthickness=0, bd=0)
    cv.pack()
    cv.create_text(40, 46, text=TITLE, anchor="w",
                   font=("Georgia", 22, "bold"), fill=fg)
    cv.create_text(40, 78, text="A short note on tooling that disappears.",
                   anchor="w", font=("Georgia", 11), fill=sub)
    yy = 128
    for line in BODY:
        cv.create_text(40, yy, text=line, anchor="w", font=("Georgia", 14), fill=fg)
        yy += 30
    if select:
        # 高亮选区：Canvas 画不了圆角，但截图里看得很真
        cv.create_rectangle(38, 128 - 11, 38 + 640, 128 + 11,
                            fill="#2F6FEB" if not dark else "#2F6FEB",
                            outline="")
        cv.create_text(40, 128, text=BODY[0], anchor="w",
                       font=("Georgia", 14), fill="#FFFFFF")
    win.update()
    return win


def shot(box, name):
    time.sleep(0.55)
    img = ImageGrab.grab(all_screens=True).crop(box)
    path = os.path.join(DOCS, name)
    img.save(path)
    print("saved", path, img.size)


def main():
    os.makedirs(DOCS, exist_ok=True)
    sys_win.set_dpi_aware()
    cfg = config.load()

    root = tk.Tk()
    root.withdraw()
    ov = ui.Overlay(root, cfg)
    root.update()

    # ---------- 浅色页面上的气泡 + 面板
    page = make_page(300, 260, 900, 300, dark=False, select=True)
    root.update()
    time.sleep(0.4)

    img, pad, cw, ch = __import__("bubble").render("pill_light", sys_win.dpi_scale())
    ov._bubble = __import__("bubble").Bubble()
    ov._bubble.show(img, pad, 700, 320)
    ov.bubble_rect = (700, 320, 700 + cw, 320 + ch)
    shot((300, 260, 300 + 900, 260 + 300), "screenshot-bubble.png")
    ov.hide_bubble()

    ov.show_result(700, 320, RESULT, SAMPLE)
    root.update()
    shot((300, 260, 300 + 900, 260 + 300), "screenshot-panel.png")
    ov.hide_panel()

    # ---------- 深色界面上的同样操作
    page2 = make_page(300, 260, 900, 300, dark=True, select=True)
    root.update()
    time.sleep(0.4)
    ov._bubble = __import__("bubble").Bubble()
    ov._bubble.show(img, pad, 700, 320)
    ov.bubble_rect = (700, 320, 700 + cw, 320 + ch)
    shot((300, 260, 300 + 900, 260 + 300), "screenshot-dark.png")
    ov.hide_bubble()
    page2.destroy()
    page.destroy()

    # ---------- 设置窗（裁到窗口本身；Key 留空，免得把真实凭据拍进去）
    safe = dict(cfg)
    safe["llm"] = dict(cfg.get("llm", {}))
    safe["llm"]["api_key"] = ""
    w = ui.open_settings(root, ov, safe, lambda c: None, on_quit=lambda: None)
    root.update()
    time.sleep(0.7)
    root.update()
    time.sleep(0.2)
    x, y = w.winfo_rootx(), w.winfo_rooty()
    shot((x, y - 30, x + w.winfo_width(), y + w.winfo_height()), "screenshot-settings.png")
    root.destroy()
    print("done")


if __name__ == "__main__":
    main()
