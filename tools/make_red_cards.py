# -*- coding: utf-8 -*-
"""生成小红书图文：1080×1440 竖图，8 张。

产出 docs/red/01-cover.png … 08-cta.png
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(HERE, "docs")
OUT = os.path.join(DOCS, "red")

W, H = 1080, 1440
M = 84                      # 页边距

BOLD = "C:/Windows/Fonts/msyhbd.ttc"
REG = "C:/Windows/Fonts/Noto Sans SC Medium (TrueType).otf"

BG = (20, 20, 22)
TEXT = (242, 242, 247)
DIM = (174, 174, 178)
FAINT = (120, 120, 126)
ACCENT = (10, 132, 255)


def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.truetype(BOLD, size)


def mix(fg, a, bg=(26, 26, 30)):
    """RGB 图上 ImageDraw 会忽略 alpha，半透明色必须自己算好。"""
    return tuple(int(fg[i] * a + bg[i] * (1 - a)) for i in range(3))


def canvas():
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        c = (int(26 + (14 - 26) * t), int(26 + (14 - 26) * t), int(30 + (16 - 30) * t))
        d.line([(0, y), (W, y)], fill=c)
    return img


def wrap(d, text, f, max_w):
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        if d.textlength(cur + ch, font=f) > max_w:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def block(d, xy, text, f, fill, max_w, lh=1.55):
    x, y = xy
    for line in wrap(d, text, f, max_w):
        d.text((x, y), line, font=f, fill=fill)
        y += int(f.size * lh)
    return y


def rounded(img, radius):
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, img.size[0] - 1, img.size[1] - 1],
                                           radius=radius, fill=255)
    out = img.convert("RGBA")
    out.putalpha(mask)
    return out


def shadow(size, radius, blur, alpha):
    pad = blur * 3
    im = Image.new("RGBA", (size[0] + pad * 2, size[1] + pad * 2), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle(
        [pad, pad + 10, pad + size[0], pad + size[1] + 10], radius=radius,
        fill=(0, 0, 0, alpha))
    return im.filter(ImageFilter.GaussianBlur(blur))


def paste_card(img, shot_path, x, y, width, radius=16, crop=None):
    shot = Image.open(shot_path).convert("RGBA")
    if crop:
        shot = shot.crop(crop)
    h = int(shot.size[1] * width / shot.size[0])
    shot = shot.resize((width, h), Image.LANCZOS)
    shot = rounded(shot, radius)
    sh = shadow(shot.size, radius, 26, 150)
    img.paste(sh, (x - 78, y - 78), sh)
    img.paste(shot, (x, y), shot)
    return h


def eyebrow(d, text, y=M, color=(150, 150, 156)):
    f = font(REG, 30)
    d.text((M, y), text, font=f, fill=color)


def title(d, text, y=150, size=78, color=TEXT, lh=1.35):
    f = font(BOLD, size)
    return block(d, (M, y), text, f, color, W - M * 2, lh)


def page_number(d, n, total=8):
    f = font(REG, 26)
    d.text((W - M - 60, H - M), f"{n:02d} / {total}", font=f, fill=(90, 90, 96))


# ---------------------------------------------------------------- 各页
def c1_cover():
    img = canvas()
    d = ImageDraw.Draw(img)

    # 顶部小标签
    f_tag = font(REG, 30)
    tag = "开源 · 免费 · 免安装"
    tw = d.textlength(tag, font=f_tag)
    d.rounded_rectangle([M, M, M + tw + 48, M + 62], radius=31,
                        fill=mix((255, 255, 255), 0.10), outline=mix((255, 255, 255), 0.15))
    d.text((M + 24, M + 13), tag, font=f_tag, fill=(206, 206, 212))

    d.text((M, 250), "划词翻译", font=font(BOLD, 150), fill=TEXT)
    block(d, (M, 430), "终于不用装插件了", font(REG, 56), (200, 200, 206), W - M * 2, 1.4)

    paste_card(img, os.path.join(DOCS, "screenshot-panel.png"), M, 640, W - M * 2,
               radius=20)

    f = font(REG, 32)
    d.text((M, H - M - 40), "Windows 10 / 11 · 20 MB · 解压即用", font=f, fill=FAINT)
    page_number(d, 1)
    img.save(os.path.join(OUT, "01-cover.png"))


def c2_pain():
    img = canvas()
    d = ImageDraw.Draw(img)
    eyebrow(d, "为什么又造一个")
    title(d, "以前的划词翻译\n都不太对", 170)

    rows = [
        ("浏览器插件", "离开浏览器就没用，PDF 里有不了一点"),
        ("PDF 阅读器", "装不了插件，只能复制到网页再翻"),
        ("全家桶", "为了一个翻译，装一整套软件"),
    ]
    y = 560
    for head, sub in rows:
        d.ellipse([M, y + 6, M + 44, y + 50], fill=mix((255, 80, 80), 0.16), outline=(255, 90, 90))
        d.line([M + 12, y + 18, M + 32, y + 38], fill=(255, 120, 120), width=6)
        d.line([M + 32, y + 18, M + 12, y + 38], fill=(255, 120, 120), width=6)
        d.text((M + 74, y), head, font=font(BOLD, 46), fill=TEXT)
        block(d, (M + 74, y + 62), sub, font(REG, 30), DIM, W - M * 2 - 74, 1.4)
        y += 196

    block(d, (M, y + 40), "所以我只做一个功能：\n选中，点一下，就地出译文。",
          font(BOLD, 40), ACCENT, W - M * 2, 1.5)
    page_number(d, 2)
    img.save(os.path.join(OUT, "02-pain.png"))


def c3_how():
    img = canvas()
    d = ImageDraw.Draw(img)
    eyebrow(d, "怎么用")
    title(d, "三步，一句话的事", 170)

    steps = [
        ("①  选中文字", "浏览器、PDF、Word、微信，都行"),
        ("②  点小气泡", "出现在选区旁边，不挡内容"),
        ("③  译文就地弹出", "贴在鼠标旁边，点外面自动收"),
    ]
    y = 460
    for head, sub in steps:
        d.text((M, y), head, font=font(BOLD, 44), fill=TEXT)
        d.text((M, y + 66), sub, font=font(REG, 30), fill=DIM)
        y += 168

    paste_card(img, os.path.join(DOCS, "screenshot-bubble.png"), M, 980, W - M * 2,
               radius=18)
    page_number(d, 3)
    img.save(os.path.join(OUT, "03-how.png"))


def c4_bubbles():
    sys.path.insert(0, HERE)
    import bubble

    img = canvas()
    d = ImageDraw.Draw(img)
    eyebrow(d, "细节")
    title(d, "连小气泡都有\n四种样子", 170)

    cells = [("pill_light", "浅色胶囊"), ("pill", "深色胶囊"),
             ("dot_light", "浅色圆点"), ("dot", "深色圆点")]
    for i, (style, label) in enumerate(cells):
        cx = M + (i % 2) * 470
        cy = 700 + (i // 2) * 300
        d.rounded_rectangle([cx, cy, cx + 420, cy + 230], radius=24,
                            fill=mix((255, 255, 255), 0.07), outline=mix((255, 255, 255), 0.12))
        chip, pad, cw, ch = bubble.render(style, 3.0)
        img.paste(chip, (cx + 210 - chip.size[0] // 2, cy + 96 - chip.size[1] // 2), chip)
        f = font(REG, 30)
        lw = d.textlength(label, font=f)
        d.text((cx + 210 - lw / 2, cy + 180), label, font=f, fill=DIM)

    block(d, (M, 1320), "改一行配置就能换，不用重装。", font(REG, 30), FAINT, W - M * 2)
    page_number(d, 4)
    img.save(os.path.join(OUT, "04-bubbles.png"))


def c5_tokens():
    img = canvas()
    d = ImageDraw.Draw(img)
    eyebrow(d, "用量透明")
    title(d, "花了多少 token\n写得明明白白", 170)

    panel = Image.open(os.path.join(DOCS, "screenshot-panel.png")).convert("RGBA")
    bar = panel.crop((560, 235, 900, 275)).resize((1200, 120), Image.LANCZOS)

    f_num = font(BOLD, 120)
    nw = d.textlength("122", font=f_num)
    d.text((M, 560), "122", font=f_num, fill=TEXT)
    d.text((M + nw + 20, 626), "tokens", font=font(REG, 42), fill=DIM)
    d.text((M + nw + 210, 560), "0.61s", font=f_num, fill=TEXT)
    d.text((M, 720), "每次翻译的消耗与耗时", font=font(REG, 32), fill=FAINT)

    d.text((M, 880), "今日累计", font=font(REG, 36), fill=DIM)
    d.text((M, 940), "1,284", font=font(BOLD, 110), fill=ACCENT)
    block(d, (M, 1090), "面板底部直接写出来，不用去后台查账单。", font(REG, 32), FAINT, W - M * 2, 1.5)

    d.rounded_rectangle([M, 1220, W - M, 1330], radius=20, fill=mix((255, 255, 255), 0.08))
    f = font(REG, 30)
    d.text((M + 36, 1252), "DeepSeek · 122 tokens · 0.61s      今日 1,284",
           font=f, fill=(200, 200, 206))
    page_number(d, 5)
    img.save(os.path.join(OUT, "05-tokens.png"))


def c6_engines():
    img = canvas()
    d = ImageDraw.Draw(img)
    eyebrow(d, "翻译引擎")
    title(d, "默认不用填 Key\n想更好就换模型", 170)

    rows = [
        ("Google", "开箱即用，不需要注册", "默认"),
        ("DeepSeek", "长句、俚语、单词释义都更准", "推荐"),
        ("任意 OpenAI 兼容", "通义、Kimi、硅基流动、本地 Ollama", "可选"),
    ]
    y = 560
    for name, desc, tag in rows:
        d.rounded_rectangle([M, y, W - M, y + 196], radius=22,
                            fill=mix((255, 255, 255), 0.07), outline=mix((255, 255, 255), 0.12))
        d.text((M + 40, y + 34), name, font=font(BOLD, 44), fill=TEXT)
        block(d, (M + 40, y + 100), desc, font(REG, 28), DIM, W - M * 2 - 200, 1.35)
        f = font(REG, 26)
        tw = d.textlength(tag, font=f)
        d.rounded_rectangle([W - M - tw - 60, y + 36, W - M - 24, y + 86], radius=25,
                            fill=mix((10, 132, 255), 0.22))
        d.text((W - M - tw - 42, y + 45), tag, font=f, fill=(140, 190, 255))
        y += 230

    block(d, (M, y + 30), "单词和短语会走词典式提示词，\n带音标、词性、释义和例句。",
          font(REG, 30), FAINT, W - M * 2, 1.6)
    page_number(d, 6)
    img.save(os.path.join(OUT, "06-engines.png"))


def c7_install():
    img = canvas()
    d = ImageDraw.Draw(img)
    eyebrow(d, "安装")
    title(d, "20 MB\n解压就能用", 170)

    steps = [
        ("下载 zip", "项目主页的 Release 里"),
        ("解压到任意位置", "不需要管理员权限"),
        ("双击 启动划词译.vbs", "没有黑框，后台常驻"),
    ]
    y = 560
    for i, (head, sub) in enumerate(steps, 1):
        d.ellipse([M, y, M + 64, y + 64], fill=mix((255, 255, 255), 0.10))
        f = font(BOLD, 32)
        num = str(i)
        nw = d.textlength(num, font=f)
        d.text((M + 32 - nw / 2, y + 10), num, font=f, fill=TEXT)
        d.text((M + 92, y + 4), head, font=font(BOLD, 42), fill=TEXT)
        d.text((M + 92, y + 66), sub, font=font(REG, 28), fill=DIM)
        y += 168

    d.rounded_rectangle([M, 1090, W - M, 1250], radius=24,
                        fill=mix((10, 132, 255), 0.10), outline=mix((10, 132, 255), 0.45))
    block(d, (M + 40, 1120), "没有 Python 环境也能跑，\n内置了运行时和全部依赖。",
          font(REG, 32), (170, 200, 255), W - M * 2 - 80, 1.5)
    page_number(d, 7)
    img.save(os.path.join(OUT, "07-install.png"))


def c8_cta():
    img = canvas()
    d = ImageDraw.Draw(img)

    paste_card(img, os.path.join(HERE, "assets", "logo.png"), M, 160, 140, radius=32)

    block(d, (M, 360), "开源的，\n随便改。", font(BOLD, 96), TEXT, W - M * 2, 1.3)

    d.text((M, 640), "MIT 协议 · 代码全部开源", font=font(REG, 36), fill=DIM)

    # 小红书不允许站外网址（会被判引流限流），这里只做搜索引导
    d.rounded_rectangle([M, 750, W - M, 920], radius=24, fill=mix((255, 255, 255), 0.08),
                        outline=mix((255, 255, 255), 0.14))
    d.text((M + 40, 780), "搜索  huaci", font=font(BOLD, 46), fill=TEXT)
    d.text((M + 40, 850), "项目地址放在我的主页简介里", font=font(REG, 28), fill=FAINT)

    block(d, (M, 980), "用着有问题、或者想加什么功能，\n去项目主页提 issue，我改得快。",
          font(REG, 34), DIM, W - M * 2, 1.6)

    d.text((M, H - M - 40), "划词译 · huaci", font=font(REG, 28), fill=(90, 90, 96))
    page_number(d, 8)
    img.save(os.path.join(OUT, "08-cta.png"))


def main():
    os.makedirs(OUT, exist_ok=True)
    for fn in (c1_cover, c2_pain, c3_how, c4_bubbles,
               c5_tokens, c6_engines, c7_install, c8_cta):
        fn()
        print("ok", fn.__name__)


if __name__ == "__main__":
    main()
