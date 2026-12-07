# -*- coding: utf-8 -*-
"""配置读写。配置文件就在程序目录下的 config.json，改完重开程序生效。"""
from __future__ import annotations

import copy
import json
import os

APP_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(APP_DIR, "config.json")

DEFAULTS = {
    "provider": "google",          # google | llm | mymemory
    "target": "zh-CN",             # 译成什么语言
    "auto_swap": True,             # 选中的是中文就自动翻成英文
    "bubble": True,                # 划词后浮出小气泡
    "bubble_style": "pill_light",  # pill_light | pill | dot_light | dot
    "bubble_need_ibeam": True,
    "tray": False,
    "ocr_engine": "auto",   # auto / windows / rapidocr                 # 是否在任务栏通知区显示图标（默认不常驻）     # 只从文本光标处开始的拖拽才弹气泡（防止拖窗口误触）
    "restore_clipboard": True,     # 读完选区后还原你原来的剪贴板
    "panel_width": 460,            # 面板宽度（96 DPI 下的像素，会按缩放自动放大）
    "hotkey": "ctrl+shift+t",
    "llm": {
        "api_key": "",
        "base_url": "https://api.deepseek.com",
        "model": "deepseek-chat",
    },
}


def _merge(base: dict, patch: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (patch or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load() -> dict:
    data = {}
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
        except Exception:
            data = {}
    cfg = _merge(DEFAULTS, data)
    if not os.path.exists(CONFIG_PATH):
        save(cfg)
    return cfg


def save(cfg: dict) -> None:
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
