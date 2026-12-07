# -*- coding: utf-8 -*-
"""屏幕取词：截图 → OCR（Windows 自带引擎）→ 文本。

用 tools/ocr.ps1 调 Windows.Media.Ocr：免安装、离线、中英文都支持。
不依赖任何 pip 包，所以在便携版里也能用。
"""
from __future__ import annotations

import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
PS1 = os.path.join(HERE, "tools", "ocr.ps1")

_CJK = r"\u3400-\u4dbf\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af"


class OcrError(Exception):
    pass


def tidy(text: str) -> str:
    """Windows OCR 会把中文按字拆开并加空格（"这 里 真 正"），这里合回去。"""
    if not text:
        return ""
    # 汉字之间、汉字与标点之间的多余空格
    text = re.sub(rf"(?<=[{_CJK}])[ \t]+(?=[{_CJK}，。、；：！？）】」』》])", "", text)
    text = re.sub(rf"(?<=[，。、；：！？（【「『《])[ \t]+(?=[{_CJK}])", "", text)
    # 收掉行首行尾空白
    lines = [ln.strip() for ln in text.splitlines()]
    # 行内多个空格压成一个（英文仍然要保留词间空格）
    lines = [re.sub(r"[ \t]{2,}", " ", ln) for ln in lines]
    return "\n".join(ln for ln in lines if ln)


def _upscale(path: str):
    """宽度小于 1400 的图放大 2 倍，返回新路径（失败返回 None）。"""
    try:
        from PIL import Image
        img = Image.open(path)
        w, h = img.size
        if w >= 1400:
            return None
        if w * h > 4000 * 3000:          # 别把超大图再放大
            return None
        up = img.resize((w * 2, h * 2), Image.LANCZOS)
        out = os.path.join(os.path.dirname(path), "_ocr_up.png")
        up.save(out)
        return out
    except Exception:
        return None


_RAPID = None
_RAPID_TRIED = False


def rapidocr_available() -> bool:
    global _RAPID, _RAPID_TRIED
    if _RAPID_TRIED:
        return _RAPID is not None
    _RAPID_TRIED = True
    try:
        from rapidocr_onnxruntime import RapidOCR  # noqa: F401
        _RAPID = RapidOCR()
    except Exception:
        _RAPID = None
    return _RAPID is not None


def _rapidocr(image_path: str) -> str:
    """RapidOCR（PP-OCRv4 的 ONNX 版）：离线、中英日韩都行，复杂排版更稳。"""
    if not rapidocr_available():
        return ""
    try:
        res, _ = _RAPID(image_path)
        if not res:
            return ""
        return tidy("\n".join(r[1] for r in res if len(r) > 1 and r[1]))
    except Exception:
        return ""


def recognize(image_path: str, lang: str = "", timeout: float = 30.0,
              engine: str = "auto") -> str:
    """识别一张图片里的文字。失败抛 OcrError。"""
    if not os.path.exists(PS1):
        raise OcrError("缺少 tools/ocr.ps1")
    if not os.path.exists(image_path):
        raise OcrError("图片不存在")

    image_path = os.path.abspath(image_path)

    # 装了 RapidOCR 就先用它（识别率更高）；没装或失败再走 Windows OCR
    if engine in ("auto", "rapidocr"):
        fast = _rapidocr(image_path)
        if fast:
            return fast
        if engine == "rapidocr":
            return ""

    # 小图先放大：Windows OCR 对字号很敏感，14px 的正文在 2 倍下识别率明显更高
    scaled = _upscale(image_path)
    if scaled:
        image_path = scaled
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
           "-File", PS1, "-Path", image_path]
    if lang:
        cmd += ["-Lang", lang]

    try:
        p = subprocess.run(cmd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace",
                           timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise OcrError("OCR 超时")
    except Exception as e:
        raise OcrError(f"OCR 调用失败：{type(e).__name__}")

    if p.returncode != 0:
        err = (p.stderr or "").strip()
        if "no-ocr-language" in err:
            raise OcrError("系统没有安装 OCR 语言包")
        first = next((ln.strip() for ln in err.splitlines() if ln.strip()), "")
        raise OcrError("OCR 失败" + (f"：{first[:70]}" if first else ""))

    text = tidy(p.stdout or "")

    # 一个字都没认出来：放大到 3 倍再试一次（小字/低对比度的兜底）
    if len(text.strip()) < 2 and not lang:
        try:
            from PIL import Image
            img = Image.open(os.path.abspath(image_path))
            w, h = img.size
            if w * 3 <= 6000:
                big = img.resize((w * 3, h * 3), Image.LANCZOS)
                out = os.path.join(os.path.dirname(os.path.abspath(image_path)),
                                   "_ocr_up3.png")
                big.save(out)
                cmd2 = cmd[:-1] + [out]
                p2 = subprocess.run(cmd2, capture_output=True, text=True,
                                    encoding="utf-8", errors="replace",
                                    timeout=timeout,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                if p2.returncode == 0:
                    t2 = tidy(p2.stdout or "")
                    if len(t2.strip()) > len(text.strip()):
                        text = t2
        except Exception:
            pass

    return text
