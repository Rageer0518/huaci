# -*- coding: utf-8 -*-
"""把 Lucide 图标（ISC 协议）光栅化成 PNG，供程序运行时着色使用。

Lucide 是 24 网格、2px 描边、圆头端帽的开源图标集，风格接近 SF Symbols。
这里不做 SVG 解析，而是用系统自带的 Edge 无头模式渲染——零依赖、像素级准确。

产出 assets/icons/{copy,pin,check,x}.png（白色 + 透明底，192px）
运行时再按需要的颜色/尺寸着色。
"""
import os
import shutil
import subprocess
import tempfile

from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "assets", "icons")

EDGE_CANDIDATES = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
)

# Lucide 图标路径（stroke 2 / 24 网格）
ICONS = {
    "copy": '<rect width="14" height="14" x="8" y="8" rx="2" ry="2"/>'
            '<path d="M4 16c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2h8c1.1 0 2 .9 2 2"/>',
    "pin": '<path d="M12 17v5"/>'
           '<path d="M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16a1 1 0 0 0 1 1h12'
           'a1 1 0 0 0 1-1v-.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V7a1 1 0 0 1 1-1 '
           '2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1v3.76z"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "swap": '<path d="m16 3 4 4-4 4"/><path d="M20 7H4"/>'
            '<path d="m8 21-4-4 4-4"/><path d="M4 17h16"/>',
    "x": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
}

SIZE = 192          # 每个图标渲染成 192px（16px 的 12 倍）
STROKE = 2.0        # Lucide 原始描边宽度


def find_edge() -> str:
    for p in EDGE_CANDIDATES:
        if os.path.exists(p):
            return p
    found = shutil.which("msedge")
    if found:
        return found
    raise SystemExit("找不到 Edge，无法渲染图标")


def build_html() -> str:
    cells = "".join(
        f'<div class="cell"><svg xmlns="http://www.w3.org/2000/svg" width="{SIZE}" height="{SIZE}" '
        f'viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="{STROKE}" '
        f'stroke-linecap="round" stroke-linejoin="round">{body}</svg></div>'
        for body in ICONS.values()
    )
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;padding:0;background:transparent}}
.row{{display:flex;gap:0}}
.cell{{width:{SIZE}px;height:{SIZE}px;display:flex;align-items:center;justify-content:center;
       background:transparent;overflow:hidden}}
</style></head><body><div class="row">{cells}</div></body></html>"""


def main():
    os.makedirs(OUT, exist_ok=True)
    tmp = tempfile.mkdtemp()
    html_path = os.path.join(tmp, "icons.html")
    png_path = os.path.join(tmp, "icons.png")
    open(html_path, "w", encoding="utf-8").write(build_html())

    edge = find_edge()
    width = SIZE * len(ICONS)
    cmd = [edge, "--headless=new", "--disable-gpu", "--hide-scrollbars",
           "--force-device-scale-factor=1",
           "--default-background-color=00000000",
           f"--window-size={width},{SIZE}",
           f"--screenshot={png_path}",
           "file:///" + html_path.replace("\\", "/")]
    subprocess.run(cmd, timeout=120, capture_output=True)

    if not os.path.exists(png_path):
        raise SystemExit("Edge 没生成截图")

    shot = Image.open(png_path).convert("RGBA")
    print("截图:", shot.size)

    for i, name in enumerate(ICONS):
        cell = shot.crop((i * SIZE, 0, (i + 1) * SIZE, SIZE))
        bbox = cell.getbbox()
        if bbox:
            # 裁到实际图形，留一点边距，方便运行时按比例缩放到同样的视觉大小
            pad = 4
            box = (max(0, bbox[0] - pad), max(0, bbox[1] - pad),
                   min(SIZE, bbox[2] + pad), min(SIZE, bbox[3] + pad))
            cell = cell.crop(box)
        # 归一化：把每个图标缩放成同样大小的方形画布（保持比例，居中）
        side = max(cell.size)
        square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        square.paste(cell, ((side - cell.width) // 2, (side - cell.height) // 2), cell)
        square = square.resize((SIZE, SIZE), Image.LANCZOS)
        path = os.path.join(OUT, f"{name}.png")
        square.save(path)
        print("写入", path, square.size)

    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
