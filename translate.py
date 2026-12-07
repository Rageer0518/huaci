# -*- coding: utf-8 -*-
"""翻译引擎。三条路，可切换、可自动兜底：

  1. google  —— 免 Key，直接调 Google 翻译网页接口（当前网络下 0.5~1s 返回）
  2. llm     —— 任意 OpenAI 兼容接口（默认指向 DeepSeek），质量最好，需要 API Key
  3. mymemory —— 免 Key 公共接口，作为最后兜底

另外负责：语言判断、中文→英文自动互换、长文本分块、单词/短语走"词典式"提示词。
"""
from __future__ import annotations

import json
import re
from difflib import SequenceMatcher

import requests

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

LANG_NAME = {
    "auto": "自动识别",
    "zh": "中文",
    "zh-CN": "简体中文",
    "zh-TW": "繁體中文",
    "en": "English",
    "ja": "日本語",
    "ko": "한국어",
    "fr": "Français",
    "de": "Deutsch",
    "es": "Español",
    "ru": "Русский",
}

GOOGLE_LANG = {"zh-CN": "zh-CN", "zh-TW": "zh-TW", "en": "en", "ja": "ja",
               "ko": "ko", "fr": "fr", "de": "de", "es": "es", "ru": "ru"}

_CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]")
# 假名 / 谚文：用来把日语、韩语从"中文"里摘出来
_KANA = re.compile(r"[\u3040-\u309f\u30a0-\u30ff]")
_HANGUL = re.compile(r"[\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]")
_HAS_SPACE_OR_PUNCT = re.compile(r"[,.!?;:，。！？；：\s]")


class TranslateError(Exception):
    pass


# ---------------------------------------------------------------- 语言判断
def cjk_ratio(text: str) -> float:
    if not text:
        return 0.0
    letters = [c for c in text if not c.isspace()]
    if not letters:
        return 0.0
    return len(_CJK.findall(text)) / len(letters)


def is_word_like(text: str) -> bool:
    """一个词或极短短语（没有句读），适合词典式解释。"""
    t = text.strip()
    return 0 < len(t) <= 24 and not _HAS_SPACE_OR_PUNCT.search(t)


def looks_untranslated(src: str, out: str) -> bool:
    """译文和原文几乎一样——多半是原文本身就不是可识别的文字
    （比如日本网站用形近汉字替换假名，复制出来全是汉字）。"""
    a = "".join((src or "").split())[:400]
    b = "".join((out or "").split())[:400]
    if len(a) < 8 or len(b) < 8:
        return False
    if max(len(a), len(b)) / min(len(a), len(b)) > 2.0:
        return False
    return SequenceMatcher(None, a, b).ratio() > 0.82


def script_of(text: str) -> str:
    """粗判文字种类：ja / ko / zh / auto。

    必须单独认日语和韩语——否则它们的汉字/谚文会被 cjk_ratio 当成中文，
    触发"中文→英文"的自动互换，最后把日文音译成一串乱码。
    """
    t = (text or "").strip()
    if not t:
        return "auto"
    letters = [c for c in t if not c.isspace()]
    n = len(letters) or 1
    hangul = len(_HANGUL.findall(t))
    kana = len(_KANA.findall(t))
    if hangul / n > 0.15:
        return "ko"
    if kana >= 2 and kana / n > 0.04:
        return "ja"
    if cjk_ratio(t) > 0.5:
        return "zh"
    return "auto"


def pick_targets(text: str, cfg: dict):
    """返回 (src_hint, target)。只有"中文原文"才自动翻成英文。"""
    target = cfg.get("target", "zh-CN")
    if cfg.get("auto_swap", True) and target.startswith("zh"):
        src = script_of(text)
        if src == "zh":
            return "zh", "en"
        # 日语 / 韩语保持目标语言，不互换
        return src, target
    return script_of(text), target


# ---------------------------------------------------------------- Google（免 Key）
def _chunks(text: str, size: int = 3600):
    text = text.strip()
    while len(text) > size:
        cut = max(text.rfind("。", 0, size), text.rfind(". ", 0, size),
                  text.rfind("\n", 0, size), text.rfind(" ", 0, size))
        cut = cut + 1 if cut > size * 0.5 else size
        yield text[:cut]
        text = text[cut:]
    if text:
        yield text


def google(text: str, tl: str, timeout: float = 8.0):
    """返回 (译文, 识别到的源语言)。"""
    url = "https://translate.googleapis.com/translate_a/single"
    params = {"client": "gtx", "sl": "auto", "tl": GOOGLE_LANG.get(tl, tl), "dt": "t"}
    headers = {"User-Agent": UA}
    out, detected = [], None
    for piece in _chunks(text):
        try:
            if len(piece) < 1500:
                r = requests.get(url, params={**params, "q": piece},
                                 headers=headers, timeout=timeout)
            else:
                r = requests.post(url, params=params, data={"q": piece},
                                  headers=headers, timeout=timeout)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            raise TranslateError(f"Google 接口失败：{type(e).__name__}") from e
        try:
            segs = data[0] or []
            out.append("".join(s[0] for s in segs if s and s[0]))
            detected = detected or (data[2] if len(data) > 2 else None)
        except Exception as e:
            raise TranslateError("Google 返回格式异常") from e
    return "".join(out).strip(), detected


# ---------------------------------------------------------------- MyMemory（免 Key 兜底）
def mymemory(text: str, tl: str, timeout: float = 8.0):
    _sc = script_of(text)
    src = {"zh": "zh-CN", "ja": "ja", "ko": "ko"}.get(_sc, "en")
    url = "https://api.mymemory.translated.net/get"
    out = []
    for piece in _chunks(text, 480):
        try:
            r = requests.get(url, params={"q": piece, "langpair": f"{src}|{GOOGLE_LANG.get(tl, tl)}"},
                             headers={"User-Agent": UA}, timeout=timeout)
            d = r.json()
            out.append((d.get("responseData") or {}).get("translatedText", ""))
        except Exception as e:
            raise TranslateError(f"MyMemory 失败：{type(e).__name__}") from e
    return " ".join(x for x in out if x).strip(), src


# ---------------------------------------------------------------- LLM（DeepSeek / 任意兼容接口）
SYS_SENTENCE = (
    "你是专业翻译。把用户给的原文翻译成{target}。"
    "只输出译文本身：不要解释、不要加引号、不要复述原文、不要加前缀。"
    "保留原文换行与标点风格，专有名词用通行译法，代码/变量名/数学符号保持原样。"
)
SYS_OCR = (
    "以下文字由 OCR 从截图中识别，可能有个别字符识别错误（例如 R 认成 A、0 认成 O）。"
    "请先结合上下文推断并纠正明显的识别错误，再翻译成{target}。"
    "游戏名、作品名、品牌等专有名词使用通行中文译名。"
    "只输出译文本身：不要解释、不要加引号、不要复述原文。"
)
SYS_AUTO = (
    "你是专业翻译。先判断原文的主要语言：如果是中文，翻译成英文；"
    "如果是其它语言（日语、韩语、英语等），翻译成简体中文。"
    "只输出译文本身：不要解释、不要加引号、不要复述原文、不要加前缀。"
    "保留原文换行与标点风格，专有名词用通行译法，代码/变量名/数学符号保持原样。"
)
SYS_WORD = (
    "用户在阅读时划选了一个词或短语。请给出紧凑的词典式解释，用{target}输出："
    "若有音标就给出音标；给出词性；2-3 条简明释义；如有常见搭配或一个例句就加一行。"
    "只输出这些，不要寒暄，不要标题。"
)


def llm(text: str, tl: str, cfg: dict, timeout: float = 30.0,
        auto_dir: bool = False, from_ocr: bool = False):
    p = cfg.get("llm") or {}
    key = (p.get("api_key") or "").strip()
    if not key:
        raise TranslateError("未配置 API Key")
    base = (p.get("base_url") or "https://api.deepseek.com").rstrip("/")
    url = base + "/chat/completions"
    target_name = LANG_NAME.get(tl, tl)
    if from_ocr and not is_word_like(text):
        sys_prompt = SYS_OCR.format(target=target_name)
    elif auto_dir and not is_word_like(text):
        # 让模型自己判方向：纯汉字的日文在字符层面和中文无法区分，本地方案做不到
        sys_prompt = SYS_AUTO
    else:
        sys_prompt = (SYS_WORD if is_word_like(text) else SYS_SENTENCE).format(
            target=target_name)
    body = {
        "model": p.get("model") or "deepseek-chat",
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": text},
        ],
        "temperature": 0.2,
        "stream": False,
    }
    try:
        r = requests.post(url, json=body, timeout=timeout,
                          headers={"Authorization": f"Bearer {key}",
                                   "Content-Type": "application/json"})
    except Exception as e:
        raise TranslateError(f"LLM 接口连不上：{type(e).__name__}") from e
    if r.status_code != 200:
        raise TranslateError(f"LLM 返回 {r.status_code}：{r.text[:120]}")
    try:
        data = r.json()
        content = data["choices"][0]["message"]["content"]
    except Exception:
        raise TranslateError("LLM 返回格式异常")
    usage = data.get("usage") or {}
    return content.strip(), "auto", {
        "prompt": usage.get("prompt_tokens"),
        "completion": usage.get("completion_tokens"),
        "total": usage.get("total_tokens"),
    }


# ---------------------------------------------------------------- 视觉模型（截图直翻）
def vision_ready(cfg: dict) -> bool:
    v = cfg.get("vision") or {}
    return bool((v.get("api_key") or "").strip())


def vision_translate(image_path: str, cfg: dict, target: str = "zh-CN",
                     timeout: float = 60.0):
    """把截图交给多模态模型：识别 + 翻译一步到位，不需要本地 OCR。"""
    import base64

    v = cfg.get("vision") or {}
    key = (v.get("api_key") or "").strip()
    if not key:
        raise TranslateError("视觉模型没配 Key")
    base = (v.get("base_url") or "https://api.openai.com/v1").rstrip("/")
    model = (v.get("model") or "gpt-4o-mini").strip()

    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    target_name = LANG_NAME.get(target, target)
    prompt = (f"识别图片里的所有文字，并翻译成{target_name}。"
              "保留原有换行和段落；游戏名、作品名、品牌等专有名词用通行中文译名；"
              "如果原文已经是目标语言，就原样输出。只输出译文，不要解释。")
    body = {
        "model": model,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url",
                 "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ],
        }],
        "temperature": 0.2,
    }
    try:
        r = requests.post(base + "/chat/completions", json=body, timeout=timeout,
                          headers={"Authorization": f"Bearer {key}",
                                   "Content-Type": "application/json"})
    except Exception as e:
        raise TranslateError(f"视觉模型连不上：{type(e).__name__}") from e
    if r.status_code != 200:
        raise TranslateError(f"视觉模型返回 {r.status_code}：{r.text[:120]}")
    try:
        data = r.json()
        out = data["choices"][0]["message"]["content"].strip()
    except Exception:
        raise TranslateError("视觉模型返回格式异常")
    usage = data.get("usage") or {}
    return out, {"prompt": usage.get("prompt_tokens"),
                 "completion": usage.get("completion_tokens"),
                 "total": usage.get("total_tokens")}


# ---------------------------------------------------------------- 统一入口
def translate(text: str, cfg: dict, from_ocr: bool = False) -> dict:
    """返回 {ok, text, provider, src, target, error}。"""
    text = (text or "").strip()
    if not text:
        return {"ok": False, "error": "没有文字可翻译"}
    limited = text[:6000]

    target_cfg = cfg.get("target", "zh-CN")
    auto_dir = bool(cfg.get("auto_swap", True)) and target_cfg.startswith("zh")
    src_hint, target = pick_targets(limited, cfg)
    provider = (cfg.get("provider") or "google").lower()

    chain = []
    if provider == "llm":
        chain = ["llm", "google", "mymemory"]
    elif provider == "mymemory":
        chain = ["mymemory", "google"]
    else:
        chain = ["google", "mymemory"]

    if len(limited) > 6000:
        pass  # 保持简单：超长文本截断，由调用方提示

    last = ""
    src_force = None
    for name in chain:
        try:
            usage = None
            if name == "llm":
                out, det, usage = llm(limited, target, cfg, auto_dir=auto_dir,
                                      from_ocr=from_ocr)
            elif name == "google":
                out, det = google(limited, target)
                # Google 会回报检测到的源语言：方向不对就补一次
                if auto_dir and det:
                    want = "en" if det.lower().startswith("zh") else target_cfg
                    if want != target:
                        out2, det2 = google(limited, want)
                        if out2:
                            out, det, target = out2, det2, want
            else:
                out, det = mymemory(limited, target)
            if not out:
                last = f"{name} 返回空结果"
                continue
            # LLM 自己决定了方向，按输出文字反推真实方向
            if auto_dir and name == "llm":
                out_is_en = script_of(out) == "auto"
                target = "en" if out_is_en else target_cfg
                if not out_is_en and src_hint in ("zh", "auto"):
                    src_force = "auto"       # 模型判定原文不是中文，就别硬写"中文"
            if src_force:
                src_show = src_force
            elif det and det != "auto":
                src_show = det
            elif src_hint != "auto":
                src_show = src_hint
            else:
                src_show = src_force or script_of(limited)
            res = {"ok": True, "text": out, "provider": name,
                   "src": src_show, "target": target,
                   "truncated": len(text) > 6000,
                   "same": looks_untranslated(limited, out)}
            if usage:
                res["usage"] = usage
            return res
        except Exception as e:
            last = str(e) or type(e).__name__
            continue
    return {"ok": False, "error": last or "翻译失败", "target": target}
