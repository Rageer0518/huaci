# -*- coding: utf-8 -*-
"""生成气泡造型对比图：四种风格 × 浅色/深色背景。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image, ImageDraw

import bubble

STYLES = [
    ("pill_light", "浅色 · 文字胶囊"),
    ("pill", "深色 · 文字胶囊"),
    ("dot_light", "浅色 · 图标圆点"),
    ("dot", "深色 · 图标圆点"),
]

SCALE = 3.0          # 放大看细节
GAP = 120
ROW_H = 230
LABEL_W = 190


def main():
    tiles = []
    for style, label in STYLES:
        img, pad, cw, ch = bubble.render(style, SCALE)
        tiles.append((style, label, img, cw, ch))

    W = LABEL_W + len(tiles) * 300 + 80
    H = 2 * ROW_H + 170
    out = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(out)
    # 上半浅色、下半深色
    d.rectangle([0, 80, W, 80 + ROW_H], fill=(246, 246, 248))
    d.rectangle([0, 80 + ROW_H, W, H], fill=(28, 28, 30))

    from PIL import ImageFont
    f = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", 30)
    d.text((30, 16), "划词气泡 · 四种造型（上=浅色网页，下=深色界面）", font=f, fill=(30, 30, 32))

    f2 = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 21)
    for i, (style, label, img, cw, ch) in enumerate(tiles):
        cx = LABEL_W + i * 300 + 40
        for row in range(2):
            cy = 80 + row * ROW_H + (ROW_H - img.size[1]) // 2
            out.paste(img, (cx, cy), img)
        col = (240, 240, 242) if False else (40, 40, 44)
        d.text((cx, 80 + ROW_H - 40), label, font=f2, fill=(120, 120, 126))
        d.text((cx, H - 46), f"{style}  {cw}×{ch}", font=f2, fill=(150, 150, 155))

    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "docs", "bubble-styles.png")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    out.save(p)
    print("saved", p, out.size)


if __name__ == "__main__":
    main()
