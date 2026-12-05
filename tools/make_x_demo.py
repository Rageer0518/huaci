# -*- coding: utf-8 -*-
"""生成 X（Twitter）用的 16:9 演示视频。

产出 docs/x/demo.mp4（1280×720，H.264，约 6 秒，循环友好）
"""
import os
import shutil
import subprocess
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
OUT_DIR = os.path.join(HERE, "docs", "x")
FRAMES = os.path.join(OUT_DIR, "_frames")
FFMPEG = shutil.which("ffmpeg") or r"C:\Users\拉吉尔\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.0-full_build\bin\ffmpeg.exe"

PX, PY, PW, PH = 300, 260, 1120, 630
FPS = 8

TITLE = "The Quiet Machine"
L1 = "The quiet hum of a well tuned machine is easy to ignore"
L2 = "until it stops. Translation should feel the same way:"
L3 = "instant, unobtrusive, always there when you need it."

SAMPLE = " ".join([L1, L2, L3])
RESULT = {
    "ok": True,
    "text": "一台调校良好的机器发出的轻微嗡鸣很容易被忽视，直到它停下。翻译也该如此。",
    "provider": "llm", "src": "auto", "target": "zh-CN", "elapsed": 0.61,
    "usage": {"prompt": 92, "completion": 30, "total": 122}, "today": 1284,
}
SEL_TEXT = "The quiet hum of a well tuned"   # 只选这一截


def build_page(selected=False):
    win = tk.Toplevel()
    win.overrideredirect(True)
    win.geometry(f"{PW}x{PH}+{PX}+{PY}")
    win.attributes("-topmost", True)
    win.configure(bg="#FFFFFF")
    cv = tk.Canvas(win, width=PW, height=PH, bg="#FFFFFF", highlightthickness=0, bd=0)
    cv.pack()
    cv.create_text(64, 84, text=TITLE, anchor="w", font=("Georgia", 38, "bold"),
                   fill="#1A1A1A")
    cv.create_text(64, 132, text="A short note on tooling that disappears.",
                   anchor="w", font=("Georgia", 19), fill="#6B6B6B")
    import tkinter.font as tkfont
    f = tkfont.Font(family="Georgia", size=26)
    sel_w = f.measure(SEL_TEXT)

    yy = 218
    for i, line in enumerate((L1, L2, L3)):
        if selected and i == 0:
            cv.create_rectangle(62, yy - 20, 62 + sel_w, yy + 20, fill="#2F6FEB", outline="")
            cv.create_text(64, yy, text=line, anchor="w", font=("Georgia", 26),
                           fill="#FFFFFF")
        else:
            cv.create_text(64, yy, text=line, anchor="w", font=("Georgia", 26),
                           fill="#1A1A1A")
        yy += 56
    win.update()
    return win, sel_w


def grab():
    time.sleep(0.28)
    img = ImageGrab.grab(all_screens=True).crop((PX, PY, PX + PW, PY + PH)).convert("RGB")
    return img.resize((1280, 720), Image.LANCZOS)


def cursor(img, x, y):
    d = ImageDraw.Draw(img)
    k = 1.45
    cx, cy = int((x - PX) * 1280 / PW), int((y - PY) * 720 / PH)
    pts = [(0, 0), (0, 26), (6, 20), (11, 31), (16, 29), (11, 18), (19, 18)]
    poly = [(cx + int(px * k), cy + int(py * k)) for px, py in pts]
    d.polygon(poly, fill="#FFFFFF", outline="#1A1A1A")
    return img


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    if os.path.isdir(FRAMES):
        shutil.rmtree(FRAMES)
    os.makedirs(FRAMES)

    sys_win.set_dpi_aware()
    root = tk.Tk()
    root.withdraw()
    cfg = config.load()
    ov = ui.Overlay(root, cfg)
    root.update()

    frames = []
    page, _ = build_page(selected=False)
    root.update()
    frames += [grab()] * 6                                  # 空白网页

    page.destroy()
    page, sel_w = build_page(selected=True)
    root.update()
    f = grab()
    frames += [cursor(f, PX + 62 + sel_w, PY + 218)] * 8    # 选中文字

    img, pad, cw, ch = bubble_mod.render("pill_light", sys_win.dpi_scale())
    ov._bubble = bubble_mod.Bubble()
    bx = PX + 62 + sel_w + 18
    by = PY + 218 - ch // 2                      # 气泡贴在选区末尾
    ov._bubble.show(img, pad, bx, by)
    ov.bubble_rect = (bx, by, bx + cw, by + ch)

    for i in range(4):                                       # 光标移向气泡
        t = (i + 1) / 4
        f = grab()
        sx, sy = PX + 62 + sel_w, PY + 218
        mx = int(sx + (bx + cw // 2 - sx) * t)
        my = int(sy + (by + ch // 2 - sy) * t)
        frames.append(cursor(f, mx, my))
    frames += [cursor(grab(), bx + cw // 2, by + ch // 2)] * 4   # 停在气泡上

    ov.hide_bubble()
    ov.show_result(bx, by, RESULT, SAMPLE)
    root.update()
    frames += [grab()] * 18                                  # 面板出现并停留

    root.destroy()

    for i, fr in enumerate(frames):
        fr.save(os.path.join(FRAMES, f"f{i:03d}.png"))

    mp4 = os.path.join(OUT_DIR, "demo.mp4")
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-framerate", str(FPS),
                    "-i", os.path.join(FRAMES, "f%03d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
                    "-movflags", "+faststart", mp4], check=True)
    print(f"saved {mp4} ({os.path.getsize(mp4)/1024:.0f} KB, {len(frames)} 帧)")
    shutil.rmtree(FRAMES)


if __name__ == "__main__":
    main()
