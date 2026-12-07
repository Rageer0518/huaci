# huaci · select-to-translate for Windows

[![check](https://github.com/Rageer0518/huaci/actions/workflows/check.yml/badge.svg)](https://github.com/Rageer0518/huaci/actions/workflows/check.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-2F6FEB.svg)](LICENSE) [![Platform](https://img.shields.io/badge/platform-Windows-0078D4.svg)](#)

**Select text anywhere on screen, click the little bubble, get the translation in place.**

No browser extension, no injected hooks into apps, no Electron shell. It works in browsers, PDF readers, Word, Notepad, chat apps — anything that can copy.

<p align="center">
  <img src="docs/demo.gif" width="760" alt="Select → bubble → panel">
</p>

<p align="center">
  <img src="docs/screenshot-bubble.png" width="404" alt="Bubble on a light page">
  <img src="docs/screenshot-dark.png" width="404" alt="Bubble on a dark UI">
</p>

Windows 10 / 11 · [MIT](LICENSE) · [中文](README.md)

## Download

- **Portable build (recommended)** → [huaci-portable-v1.3.6-win64.zip](https://github.com/Rageer0518/huaci/releases/download/v1.3.6/huaci-portable-v1.3.6-win64.zip)
  Unzip and double-click `启动划词译.vbs`. **No Python installation required** (~20 MB)
- **From source** → `pip install -r requirements.txt`, then double-click `启动.vbs`


---

## Why

Most select-to-translate tools are either browser extensions (stuck inside the browser) or bundled into a heavy suite.

This one is deliberately thin: a single job, implemented close to the OS.

- **Works everywhere** — a global mouse/keyboard hook plus a simulated `Ctrl+C` to read the selection.
- **Works out of the box** — the default provider is a keyless Google endpoint.
- **Bring your own model** — paste a DeepSeek key, or point it at any OpenAI-compatible endpoint (OpenAI, Kimi, Qwen, local Ollama).
- **Stays out of the way** — no focus stealing, no taskbar icon by default, no notifications.

## Features

| | |
| --- | --- |
| Select → bubble | A small bubble appears next to the selection; click it |
| Global hotkey | `Ctrl+Shift+T` translates the current selection without the bubble |
| Screen OCR | `Ctrl+Alt+S` — drag a box, OCR it, translate. Works on images, videos and games |
| Multiple engines | Google (keyless) / any OpenAI-compatible LLM / MyMemory fallback |
| Cost visibility | The panel footer shows tokens, latency and today's running total |
| Auto direction | Chinese selections translate to English and vice versa |
| Four bubble styles | light/dark × text pill/icon dot, switch with `bubble_style` |
| Plain Python | No Electron, no Qt, no WebView; the whole UI is a few hundred lines |

## Quick start

```bash
git clone https://github.com/Rageer0518/huaci.git
cd huaci
pip install -r requirements.txt
copy config.example.json config.json
```

Double-click **`启动.vbs`** (or run `pythonw app.py`).

Optional autostart: double-click `autostart_on.vbs` to install, `autostart_off.vbs` to remove.

## Usage

1. Select text in any window.
2. Release the mouse — a small bubble appears next to the selection.
3. Click it — the translation panel opens in place.

| Shortcut | Action |
| --- | --- |
| `Ctrl+Shift+T` | Translate the current selection |
| `Ctrl+Shift+O` | Settings |
| `Ctrl+Shift+Q` | Quit |
| `Esc` | Close the panel |
| `Ctrl+Alt+S` | Screen-OCR translation (drag a box) |
| `Ctrl+Alt+H` | **Launch the app** (works even when it isn't running) |

The panel can be dragged; `复制` copies the translation; clicking outside dismisses it —
press **「钉住」** to pin it so it stays while you work.

> The `Ctrl+Shift+*` hotkeys are registered by the app itself, so they do nothing while it
> isn't running. `Ctrl+Alt+H` lives on a Start Menu shortcut and is handled by Explorer,
> which is why it can start the app. Reinstall / change it with
> Double-click **`安装快捷键.vbs`** once. To change it:
> `powershell -ExecutionPolicy Bypass -File tools\install_hotkey.ps1 -Hotkey "CTRL+ALT+F"`.

## Configuration

Settings (`Ctrl+Shift+O`) are written to `config.json`:

| Key | Meaning |
| --- | --- |
| `provider` | `google` / `llm` / `mymemory` |
| `target` | `zh-CN` `en` `ja` `ko` … |
| `auto_swap` | Translate Chinese source to English |
| `bubble` | Show the bubble after selecting |
| `bubble_style` | `pill_light` `pill` `dot_light` `dot` |
| `bubble_need_ibeam` | Only show the bubble when the drag starts over a text cursor |
| `restore_clipboard` | Restore your clipboard after reading the selection |
| `tray` | Show a notification-area icon (off by default) |
| `llm.api_key` | Required for `provider=llm`; without it the app falls back to Google |

Single words and short phrases get a dictionary-style prompt (phonetics, part of speech, senses, examples).

## How it works

Three decisions that make or break the thing:

1. **Read the selection with a simulated `Ctrl+C`, not UI Automation.**
   UIA only exposes selected text in some apps — PDF readers and many older programs don't implement it. `Ctrl+C` is the one mechanism that works nearly everywhere. It costs a brief clipboard takeover, restored immediately afterwards.
   When triggered by a hotkey, the app first waits for modifiers to be released — otherwise the Shift you are still holding turns the injected copy into `Ctrl+Shift+C`, which most apps ignore.

2. **Every overlay is a non-activating window (`WS_EX_NOACTIVATE`).**
   Otherwise the panel steals the foreground on show, which clears the selection in the source app, and the copy lands on ourselves.

3. **The click on the bubble is swallowed by the global hook.**
   Left alone, the click falls through to the window underneath, which clears the selection before we can copy it. So the click is detected by coordinates in the hook, not by window events.

The bubble itself is a **layered window** (`UpdateLayeredWindow`) painted from a PIL-rendered bitmap. It requires **premultiplied alpha** BGRA; passing straight alpha leaves a white haze around every translucent pixel — the most subtle bug in this project so far.

## Known limitations

- **Elevated windows** (Task Manager, admin apps) ignore synthetic `Ctrl+C` from a normal process — Windows UIPI.
- **Text inside images / videos** goes through screen OCR (`Ctrl+Alt+S`), which uses the
  built-in `Windows.Media.Ocr` engine — it needs a Chinese or English OCR language pack,
  present by default on most Windows installs.
- The clipboard is briefly used and restored; clipboard-history tools may record the intermediate entry.
- A few custom-drawn apps (some games, UWP) don't honour synthetic `Ctrl+C`.
- Windows only. macOS would need a separate Accessibility-API implementation.

## Development

```bash
python app.py --selftest           # hooks, clipboard, translation endpoints
python app.py --demo               # UI only, no hooks installed
python tools/e2e.py                # end-to-end: drag → bubble → click → panel
python tools/make_screenshots.py   # regenerate README screenshots
python tools/make_icon.py          # regenerate icons
python tools/bubble_preview.py     # render the four bubble styles for comparison
```

Set `HUACI_DEBUG=1` to log every hook event to `huaci.log`.

## License

[MIT](LICENSE)
