# -*- coding: utf-8 -*-
"""生成 GitHub 社交预览卡（1280×640），手动上传到仓库 Settings → Social preview。"""
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(HERE, "docs")
W, H = 1280, 640

F_BOLD = "C:/Windows/Fonts/msyhbd.ttc"
F_REG = "C:/Windows/Fonts/Noto Sans SC Medium (TrueType).otf"


def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.truetype(F_BOLD, size)


def rounded(img, radius):
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, img.size[0] - 1, img.size[1] - 1],
                                           radius=radius, fill=255)
    out = img.convert("RGBA")
    out.putalpha(mask)
    return out


def shadow(size, radius, blur, alpha):
    pad = blur * 3
    w, h = size[0] + pad * 2, size[1] + pad * 2
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle(
        [pad, pad + 8, pad + size[0], pad + size[1] + 8], radius=radius,
        fill=(0, 0, 0, alpha))
    return im.filter(ImageFilter.GaussianBlur(blur))


def main():
    # 背景：深色竖向渐变 + 一层很淡的径向光
    bg = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(bg)
    for y in range(H):
        t = y / (H - 1)
        col = (int(26 + (14 - 26) * t), int(26 + (14 - 26) * t), int(30 + (16 - 30) * t))
        d.line([(0, y), (W, y)], fill=col)

    halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(halo).ellipse([-200, -420, 900, 420], fill=(90, 110, 255, 40))
    halo = halo.filter(ImageFilter.GaussianBlur(120))
    bg = Image.alpha_composite(bg.convert("RGBA"), halo).convert("RGB")

    img = bg.convert("RGBA")
    d = ImageDraw.Draw(img)

    # 左侧：图标 + 标题 + 一句话
    sys.path.insert(0, HERE)
    import bubble as bubble_mod

    logo = Image.open(os.path.join(HERE, "assets", "logo.png")).convert("RGBA")
    logo = logo.resize((88, 88), Image.LANCZOS)
    img.paste(logo, (72, 92), logo)

    f_title = font(F_BOLD, 72)
    f_sub = font(F_REG, 22)
    f_desc = font(F_REG, 25)
    f_url = font(F_REG, 23)
    f_tag = font(F_REG, 19)

    d.text((178, 78), "划词译", font=f_title, fill=(242, 242, 247))
    d.text((184, 164), "huaci · select-to-translate", font=f_sub, fill=(142, 142, 147))

    d.text((72, 262), "在任意窗口选中文字，", font=f_desc, fill=(242, 242, 247))
    d.text((72, 300), "点一下气泡就地翻译。", font=f_desc, fill=(242, 242, 247))
    d.text((72, 344), "不绑浏览器 · 不抢焦点 · 纯 Python", font=f_sub, fill=(150, 150, 156))

    tags = ["免密钥可用", "任意程序", "今日 tokens"]
    x = 72
    for t in tags:
        tw = d.textbbox((0, 0), t, font=f_tag)[2]
        w = tw + 30
        d.rounded_rectangle([x, 396, x + w, 434], radius=19, fill=(255, 255, 255, 20),
                            outline=(255, 255, 255, 28))
        d.text((x + 15, 403), t, font=f_tag, fill=(198, 198, 204))
        x += w + 10

    d.text((72, 552), "github.com/Rageer0518/huaci", font=f_url, fill=(108, 108, 116))

    # 右侧：面板（从截图里裁出来）+ 气泡
    # 右侧：整张「网页 + 面板」截图，看起来像真实使用场景
    shot = Image.open(os.path.join(DOCS, "screenshot-panel.png")).convert("RGBA")
    pw = 620
    shot = shot.resize((pw, int(shot.size[1] * pw / shot.size[0])), Image.LANCZOS)
    shot = rounded(shot, 14)
    px, py = 605, 214
    sh = shadow(shot.size, 14, 22, 140)
    img.paste(sh, (px - 66, py - 66), sh)
    img.paste(shot, (px, py), shot)

    chip, chip_pad, cw, ch = bubble_mod.render("pill_light", 2.2)
    img.paste(chip, (px + 40 - chip_pad, py - chip.size[1] + 26), chip)

    out = os.path.join(DOCS, "social-preview.png")
    img.convert("RGB").save(out, quality=95)
    print("saved", out, img.size)


if __name__ == "__main__":
    main()
