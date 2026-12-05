# -*- coding: utf-8 -*-
"""每日 token 用量统计。存 usage.json，按日期累计，只保留最近 90 天。"""
from __future__ import annotations

import json
import os
import time

from config import APP_DIR

PATH = os.path.join(APP_DIR, "usage.json")


def _load() -> dict:
    try:
        with open(PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save(data: dict) -> None:
    try:
        with open(PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _key() -> str:
    return time.strftime("%Y-%m-%d")


def add(tokens) -> int:
    """记一笔，返回今天累计。"""
    if not tokens:
        return today()
    data = _load()
    k = _key()
    data[k] = int(data.get(k, 0)) + int(tokens)
    if len(data) > 90:
        for old in sorted(data)[:-90]:
            data.pop(old, None)
    _save(data)
    return data[k]


def today() -> int:
    return int(_load().get(_key(), 0))


def total() -> int:
    return sum(int(v) for v in _load().values())
