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


def recognize(image_path: str, lang: str = "", timeout: float = 30.0) -> str:
    """识别一张图片里的文字。失败抛 OcrError。"""
    if not os.path.exists(PS1):
        raise OcrError("缺少 tools/ocr.ps1")
    if not os.path.exists(image_path):
        raise OcrError("图片不存在")

    # WinRT 的 GetFileFromPathAsync 不认正斜杠，统一换成反斜杠
    image_path = os.path.abspath(image_path)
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

    return tidy(p.stdout or "")
