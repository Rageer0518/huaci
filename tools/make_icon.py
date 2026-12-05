# -*- coding: utf-8 -*-
"""生成应用图标：石墨灰 squircle + 白色「文A」。

用中性灰而不是饱和色，靠层次和描边显质感（苹果那套）。
产出 assets/huaci.ico 与 assets/logo.png。
"""
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "assets")

TOP = (74, 74, 78)      # #4A4A4E
BOTTOM = (26, 26, 28)   # #1A1A1C


def font(size):
    for path in ("C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/msyh.ttc",
                 "C:/Windows/Fonts/simhei.ttf"):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def make(size=512):
    S = 4                      # 超采样，最后降采样得到平滑边缘
    n = size * S
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))

    # 竖向渐变
    grad = Image.new("RGBA", (n, n))
    gd = ImageDraw.Draw(grad)
    for y in range(n):
        t = y / max(1, n - 1)
        col = tuple(int(TOP[i] + (BOTTOM[i] - TOP[i]) * t) for i in range(3))
        gd.line([(0, y), (n, y)], fill=col + (255,))

    radius = int(n * 0.225)
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, n - 1, n - 1], radius=radius, fill=255)
    img.paste(grad, (0, 0), mask)
    img.putalpha(mask)

    d = ImageDraw.Draw(img)

    # 顶部的高光边：一道 1px 的浅色描边，像玻璃的折光
    d.rounded_rectangle([1, 1, n - 2, n - 2], radius=radius,
                        outline=(255, 255, 255, 34), width=max(1, int(S)))

    # 底部一层更暗的收边，增加体积感（模糊一下，避免出现一道硬痕）
    shade = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    ImageDraw.Draw(shade).rounded_rectangle(
        [0, int(n * 0.45), n - 1, n - 1], radius=radius, fill=(0, 0, 0, 38))
    shade = shade.filter(ImageFilter.GaussianBlur(int(n * 0.06)))
    shade = Image.composite(shade, Image.new("RGBA", (n, n), (0, 0, 0, 0)), mask)
    img = Image.alpha_composite(img, shade)
    d = ImageDraw.Draw(img)

    # 「文A」：文大一点，A 小一点并略暗，形成层次
    big = font(int(n * 0.375))
    small = font(int(n * 0.255))
    t1, t2 = "文", "A"
    b1 = d.textbbox((0, 0), t1, font=big)
    b2 = d.textbbox((0, 0), t2, font=small)
    w1, h1 = b1[2] - b1[0], b1[3] - b1[1]
    w2, h2 = b2[2] - b2[0], b2[3] - b2[1]
    gap = int(n * 0.02)
    total = w1 + gap + w2
    x = (n - total) / 2
    base = n / 2 + h1 * 0.29
    d.text((x - b1[0], base - h1 - b1[1]), t1, font=big, fill=(255, 255, 255, 246))
    d.text((x + w1 + gap - b2[0], base - h2 - b2[1]), t2, font=small,
           fill=(224, 224, 228, 210))

    return img.resize((size, size), Image.LANCZOS)


def main():
    os.makedirs(OUT, exist_ok=True)
    big = make(512)
    ico = os.path.join(OUT, "huaci.ico")
    big.save(ico, sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    big.resize((76, 76), Image.LANCZOS).save(os.path.join(OUT, "logo.png"))
    print("写入", ico, "与 logo.png")


if __name__ == "__main__":
    main()
