# -*- coding: utf-8 -*-
"""生成「版本更新」主题的小红书图（1080×1440，5 张）。

和首发的 8 张区分开：这套只讲"这次改了什么"。
产出 docs/red-update/01-change.png … 05-install.png
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import make_red_cards as base   # noqa: E402  复用配色/排版工具

DOCS = os.path.join(HERE, "docs")
OUT = os.path.join(DOCS, "red-update")
W, H = base.W, base.H
M = base.M
TEXT, DIM, FAINT = base.TEXT, base.DIM, base.FAINT
ACCENT = base.ACCENT
canvas, font, block, rounded, shadow = (
    base.canvas, base.font, base.block, base.rounded, base.shadow)
font_reg = base.font


def eyebrow(d, text, y=M, color=(150, 150, 156)):
    d.text((M, y), text, font=base.font(base.REG, 30), fill=color)


def title(d, text, y=150, size=76):
    f = base.font(base.BOLD, size)
    return block(d, (M, y), text, f, TEXT, W - M * 2, 1.34)


def panel_img():
    """面板截图：裁掉保存时留的 8px 桌面边，只留面板本身。"""
    im = Image.open(os.path.join(DOCS, "screenshot-panel.png")).convert("RGBA")
    return im.crop((11, 11, im.width - 11, im.height - 11))


def paste(img, src, x, y, width, radius=16):
    shot = panel_img() if src == "panel" else Image.open(src).convert("RGBA")
    h = int(shot.size[1] * width / shot.size[0])
    shot = shot.resize((width, h), Image.LANCZOS)
    shot = rounded(shot, radius)
    sh = shadow(shot.size, radius, 24, 150)
    img.paste(sh, (x - 72, y - 72), sh)
    img.paste(shot, (x, y), shot)
    return h


def page(d, n, total=5):
    d.text((W - M - 60, H - M), f"{n:02d} / {total}",
           font=font(base.REG, 26), fill=(90, 90, 96))


# ---------------------------------------------------------------- 1 封面
def c1():
    img = canvas()
    d = ImageDraw.Draw(img)
    f_tag = font(base.REG, 30)
    tag = "v1.3 更新"
    tw = d.textlength(tag, font=f_tag)
    d.rounded_rectangle([M, M, M + tw + 48, M + 62], radius=31,
                        fill=base.mix((255, 255, 255), 0.10),
                        outline=base.mix((255, 255, 255), 0.15))
    d.text((M + 24, M + 13), tag, font=f_tag, fill=(206, 206, 212))

    title(d, "上次发完，\n我改了 5 件事", 230, 96)

    block(d, (M, 560), "都是评论区说的。", font(base.REG, 40), DIM, W - M * 2, 1.4)

    paste(img, "panel", M, 720, W - M * 2, 18)

    d.text((M, H - M - 40), "划词译 · Windows · 免费开源",
           font=font(base.REG, 30), fill=FAINT)
    page(d, 1)
    img.save(os.path.join(OUT, "01-change.png"))


# ---------------------------------------------------------------- 2 截屏翻译
def c2():
    img = canvas()
    d = ImageDraw.Draw(img)
    eyebrow(d, "新功能")
    title(d, "选不中的文字\n也能翻了", 170)

    # 模拟"视频画面 + 框选"
    box = [M, 560, W - M, 930]
    d.rounded_rectangle(box, radius=20, fill=(38, 40, 46))
    d.text((M + 40, 610), "When the storm hit the shore,", font=font(base.REG, 36),
           fill=(230, 230, 235))
    d.text((M + 40, 665), "everyone forgot about the plan.", font=font(base.REG, 36),
           fill=(230, 230, 235))

    sel = [M + 28, 585, W - M - 180, 720]
    d.rectangle(sel, outline=ACCENT, width=4)
    # 四角短标记
    for (x, y, dx, dy) in ((sel[0], sel[1], 1, 1), (sel[2], sel[1], -1, 1),
                           (sel[0], sel[3], 1, -1), (sel[2], sel[3], -1, -1)):
        d.line([x, y, x + 18 * dx, y], fill=ACCENT, width=6)
        d.line([x, y, x, y + 18 * dy], fill=ACCENT, width=6)

    d.text((M, 980), "按 Ctrl+Alt+S  →  框一块区域  →  它自己认字再翻译",
           font=font(base.REG, 32), fill=DIM)
    block(d, (M, 1040), "图片、视频、游戏里的字都能用。\n用的是 Windows 自带的 OCR，不联网、不装库。",
          font(base.REG, 30), FAINT, W - M * 2, 1.5)
    page(d, 2)
    img.save(os.path.join(OUT, "02-ocr.png"))


# ---------------------------------------------------------------- 3 钉住
def c3():
    img = canvas()
    d = ImageDraw.Draw(img)
    eyebrow(d, "新功能")
    title(d, "面板能钉住了", 170)

    block(d, (M, 360), "以前点一下别处，面板就没了。\n现在点右上角那颗图钉，它就一直待着。",
          font(base.REG, 34), DIM, W - M * 2, 1.6)

    paste(img, "panel", M, 620, W - M * 2, 18)

    d.text((M, 1080), "边看边抄、对着填表的时候很省事。",
           font=font(base.REG, 32), fill=FAINT)
    page(d, 3)
    img.save(os.path.join(OUT, "03-pin.png"))


# ---------------------------------------------------------------- 4 界面
def c4():
    img = canvas()
    d = ImageDraw.Draw(img)
    eyebrow(d, "界面")
    title(d, "图标重做了一遍", 170)

    # 旧：三个散着的 Segoe 图标（之前的样子）
    d.rounded_rectangle([M, 500, W - M, 690], radius=20,
                        fill=base.mix((255, 255, 255), 0.05),
                        outline=base.mix((255, 255, 255), 0.08))
    d.text((M + 36, 520), "之前：三个散着的图标", font=font(base.REG, 26), fill=FAINT)

    from PIL import ImageFilter
    font_path = next((p for p in ("C:/Windows/Fonts/SegoeIcons.ttf",
                                  "C:/Windows/Fonts/segmdl2.ttf")
                      if os.path.exists(p)), None)
    glyphs = ("\uE718", "\uE8C8", "\uE711")
    if font_path:
        for i, ch in enumerate(glyphs):
            n = 72 * 4
            cell = Image.new("RGBA", (n, n), (0, 0, 0, 0))
            gd = ImageDraw.Draw(cell)
            f = ImageFont.truetype(font_path, n)
            b = gd.textbbox((0, 0), ch, font=f)
            gd.text(((n - (b[2] - b[0])) / 2 - b[0], (n - (b[3] - b[1])) / 2 - b[1]),
                    ch, font=f, fill=(142, 142, 147, 255))
            cell = cell.filter(ImageFilter.MaxFilter(3)).resize((72, 72), Image.LANCZOS)
            img.paste(cell, (M + 120 + i * 150, 586), cell)

    # 新：胶囊分组（直接从面板截图上裁）
    d.rounded_rectangle([M, 740, W - M, 940], radius=20,
                        fill=base.mix((255, 255, 255), 0.05),
                        outline=base.mix((10, 132, 255), 0.45))
    d.text((M + 36, 760), "现在：收进一个胶囊", font=font(base.REG, 26), fill=(140, 190, 255))
    try:
        pnl = panel_img()
        bar = pnl.crop((pnl.width - 122, 18, pnl.width - 10, 48))
        bar = bar.resize((bar.width * 3, bar.height * 3), Image.LANCZOS)
        img.paste(bar, (M + 120, 800), bar)
    except Exception as e:
        print("裁胶囊失败:", e)

    block(d, (M, 1000), "换成 Lucide 图标，笔画加粗一档，\n三个按钮收进一个胶囊里，悬停会单格高亮。",
          font(base.REG, 30), FAINT, W - M * 2, 1.55)
    page(d, 4)
    img.save(os.path.join(OUT, "04-icons.png"))


# ---------------------------------------------------------------- 5 安装
def c5():
    img = canvas()
    d = ImageDraw.Draw(img)
    eyebrow(d, "还是老样子")
    title(d, "18MB\n解压就能用", 170)

    rows = [
        ("不受影响的", "浏览器、PDF、Word、微信照旧"),
        ("不用注册", "默认引擎免密钥，装了就能翻"),
        ("不占任务栏", "后台待着，要它才出来"),
    ]
    y = 540
    for head, sub in rows:
        d.text((M, y), head, font=font(base.BOLD, 42), fill=TEXT)
        block(d, (M, y + 62), sub, font(base.REG, 30), DIM, W - M * 2, 1.4)
        y += 168

    block(d, (M, 1080), "这次主要是补功能、修问题，\n核心用法一点没改。",
          font(base.REG, 34), FAINT, W - M * 2, 1.55)
    page(d, 5)
    img.save(os.path.join(OUT, "05-install.png"))


def main():
    os.makedirs(OUT, exist_ok=True)
    for fn in (c1, c2, c3, c4, c5):
        fn()
        print("ok", fn.__name__)


if __name__ == "__main__":
    main()
