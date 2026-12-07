# -*- coding: utf-8 -*-
"""划词译 —— 屏幕上任意位置选中文字，点小圆点或按 Ctrl+Shift+T 就地翻译。

热键：
    Ctrl+Shift+T   翻译当前选中的文字（不依赖小圆点）
    Ctrl+Shift+O   打开设置
    Ctrl+Shift+Q   退出
    Esc            关闭翻译面板

启动：pythonw app.py   （双击 启动.vbs 也行）
"""
from __future__ import annotations

import os
import queue
import sys
import threading
import time
import tkinter as tk

import capture
import config
import ocr
import sys_win
import translate
import tray
import usage
import ui

LOG_PATH = os.path.join(config.APP_DIR, "huaci.log")

VK_T, VK_O, VK_Q, VK_ESC = 0x54, 0x4F, 0x51, 0x1B
VK_S = 0x53


def log(msg: str) -> None:
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except Exception:
        pass


def _redirect_streams() -> None:
    """pythonw 启动时 stdout/stderr 是 None：任何 traceback 都会凭空消失，
    甚至写 stderr 时二次报错把进程带走。统一接到日志文件里。"""
    try:
        if sys.stdout is not None and sys.stderr is not None:
            return
        f = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = f
        if sys.stderr is None:
            sys.stderr = f
    except Exception:
        pass


def _install_error_traps(root: tk.Tk) -> None:
    """任何一层出异常都落盘，不再静默消失。"""
    import traceback

    def make(prefix):
        def handler(exc_type, exc, tb):
            try:
                log(prefix + "".join(traceback.format_exception(exc_type, exc, tb)))
            except Exception:
                pass
        return handler

    sys.excepthook = make("未捕获异常: ")
    try:
        threading.excepthook = lambda a: make("线程异常: ")(
            a.exc_type, a.exc_value, a.exc_traceback)
    except Exception:
        pass
    root.report_callback_exception = make("界面回调异常: ")


class App:
    def __init__(self, demo: bool = False):
        self.cfg = config.load()
        self.demo = demo
        self.root = tk.Tk()
        self.root.withdraw()
        _install_error_traps(self.root)
        self.q: queue.Queue = queue.Queue()
        self.ov = ui.Overlay(self.root, self.cfg)
        self.ov.on_bubble_click = self.on_bubble_click
        self.ov.on_swap = self.swap_direction

        self._busy = False
        self._last_drag = 0.0
        self._bubble_hide_job = None
        self._swallow_up = False
        self._capturing = None

        self.hooks = None
        self.tray = None
        self._settings_win = None
        if not demo:
            self.hooks = sys_win.GlobalHooks(self.on_event)
            self.hooks.start()
            try:
                self.root.iconbitmap(self.ov.icon_path)
            except Exception:
                pass
            if self.cfg.get("tray", False):
                try:
                    self.tray = tray.Tray(
                        self.ov.icon_path,
                        "划词译 · 选中文字点小圆点",
                        self._tray_action)
                    self.tray.debug = ((lambda m: log(f"tray: {m}"))
                                       if os.environ.get("HUACI_DEBUG") else None)
                    if not self.tray.start():
                        log("托盘图标创建失败（不影响划词）")
                except Exception as e:
                    log(f"托盘启动异常: {e!r}")

        self.root.after(25, self.pump)
        if not demo:
            self.root.after(600, self.intro)

    # ------------------------------------------------------------ 钩子事件（非 UI 线程）
    def on_event(self, ev: dict) -> bool:
        """返回 True = 吞掉这次输入，不让它到达任何窗口。"""
        try:
            t = ev.get("type")
            if os.environ.get("HUACI_DEBUG"):
                log(f"event {ev}")

            if t == "down":
                x, y = ev["x"], ev["y"]
                # 点在气泡上：直接把这次点击吃掉。否则点击会穿透到下面的源窗口，
                # 源窗口一收到点击就会清掉选区，紧接着的 Ctrl+C 就复制不到了。
                if self.ov.bubble_visible() and ui.point_in(self.ov.bubble_rect, x, y):
                    self.q.put(("bubble_click",))
                    self._swallow_up = True
                    return True
                self._swallow_up = False
                self.q.put(("down", x, y))
                return False

            if t == "up":
                if self._swallow_up:
                    self._swallow_up = False
                    return True
                return False

            if t == "drag_end":
                if not self.cfg.get("bubble", True):
                    return False
                if self.cfg.get("bubble_need_ibeam", True) and not ev.get("text", False):
                    return False      # 不是在文本区域开始的拖拽（拖窗口/滚动条）
                now = time.time()
                if now - self._last_drag < 0.05:
                    return False
                self._last_drag = now
                self.q.put(("drag", ev["x"], ev["y"]))
                return False

            if t == "key":
                if ev.get("vk") == VK_ESC:
                    self.q.put(("esc",))
                    return False          # Esc 不吞，前台程序照常收到
                return self._hotkey(ev)
        except Exception as e:  # 钩子里绝不能抛异常
            log(f"on_event error: {e}")
        return False

    def _hotkey(self, ev: dict) -> bool:
        # Ctrl+Alt+S：截屏翻译（图片、视频里选不中文字的场景）
        if ev.get("ctrl") and ev.get("alt") and not ev.get("shift") \
                and ev.get("vk") == VK_S:
            self.q.put(("hotkey", "ocr"))
            return True
        if not (ev.get("ctrl") and ev.get("shift")) or ev.get("alt"):
            return False
        vk = ev.get("vk")
        if vk == VK_T:
            self.q.put(("hotkey", "translate"))
            return True
        if vk == VK_O:
            self.q.put(("hotkey", "settings"))
            return True
        if vk == VK_Q:
            self.q.put(("hotkey", "quit"))
            return True
        return False

    # ------------------------------------------------------------ UI 线程
    def pump(self):
        try:
            while True:
                kind, *args = self.q.get_nowait()
                try:
                    self.handle(kind, *args)
                except Exception as e:
                    log(f"handle {kind} error: {e}")
        except queue.Empty:
            pass
        self.root.after(25, self.pump)

    def handle(self, kind: str, *args):
        if kind == "bubble_click":
            self.on_bubble_click()
        elif kind == "drag":
            x, y = args
            self.ov.hide_panel()
            self.ov.show_bubble(x, y)
            self._schedule_bubble_hide()
        elif kind == "down":
            x, y = args
            if self.ov.bubble_visible() and not ui.point_in(self.ov.bubble_rect, x, y):
                self.ov.hide_bubble()
            if (self.ov.panel_visible() and not self.ov.panel_pinned()
                    and not ui.point_in(self.ov.panel_rect, x, y)):
                self.ov.hide_panel()
        elif kind == "tray":
            action = args[0]
            if action == "settings":
                self.open_settings()
            elif action == "toggle":
                self.toggle_bubble()
            elif action == "quit":
                self.quit()
        elif kind == "hotkey":
            action = args[0]
            if action == "translate":
                self.translate_now()
            elif action == "ocr":
                self.start_ocr()
            elif action == "settings":
                self.open_settings()
            elif action == "quit":
                self.quit()
        elif kind == "loading":
            x, y = args
            self.ov.show_loading(x, y, "", self.cfg.get("target", "zh-CN"))
        elif kind == "error":
            x, y, msg = args
            self.ov.show_error(x, y, msg)
        elif kind == "result":
            x, y, res, original = args
            if res.get("ok"):
                self.ov.show_result(x, y, res, original)
            else:
                self.ov.show_error(x, y, res.get("error") or "翻译失败")
        elif kind == "esc":
            self.ov.hide_panel()
            self.ov.hide_bubble()

    def _schedule_bubble_hide(self, ms: int = 6000):
        if self._bubble_hide_job:
            try:
                self.root.after_cancel(self._bubble_hide_job)
            except Exception:
                pass
        self._bubble_hide_job = self.root.after(ms, self._auto_hide_bubble)

    def _auto_hide_bubble(self):
        self._bubble_hide_job = None
        if not ui.point_in(self.ov.bubble_rect, *sys_win.cursor_pos()):
            self.ov.hide_bubble()

    # ------------------------------------------------------------ 换向
    def swap_direction(self, x: int, y: int, text: str, target: str):
        """点面板上的语言对：反过来翻一次（关掉 auto_swap，避免又换回去）。"""
        if self._busy or not text:
            return
        new_target = "zh-CN" if str(target).startswith("en") else "en"
        cfg = dict(self.cfg)
        cfg["target"] = new_target
        cfg["auto_swap"] = False
        self.ov.show_loading(x, y, "", new_target)
        self._busy = True
        threading.Thread(target=self._swap_work,
                         args=(text, cfg, x, y), daemon=True).start()

    def _swap_work(self, text, cfg, x, y):
        try:
            t0 = time.time()
            res = translate.translate(text, cfg)
            res["elapsed"] = time.time() - t0
            tok = (res.get("usage") or {}).get("total")
            if tok:
                usage.add(int(tok))
            res["today"] = usage.today()
            self.q.put(("result", x, y, res, text))
        except Exception as e:
            self.q.put(("error", x, y, f"出错：{e}"))
        finally:
            self._busy = False

    # ------------------------------------------------------------ 截屏翻译
    def start_ocr(self):
        if self._capturing is not None or self._busy:
            return
        self.ov.hide_bubble()
        self.ov.hide_panel()
        self._capturing = capture.RegionCapture(self.root, self._on_region)
        self._capturing.start()

    def _on_region(self, img, err=None):
        self._capturing = None
        if err:
            x, y = sys_win.cursor_pos()
            self.ov.show_error(x, y, err)
            return
        if img is None:
            return
        try:
            path = capture.save_temp(img)
            try:
                img.save(os.path.join(config.APP_DIR, "huaci_last_ocr.png"))
            except Exception:
                pass
            log(f"截屏 OCR：{img.size[0]}x{img.size[1]}")
        except Exception as e:
            x, y = sys_win.cursor_pos()
            self.ov.show_error(x, y, f"截图失败：{e}")
            return
        x, y = sys_win.cursor_pos()
        self.ov.show_loading(x, y, "", self.cfg.get("target", "zh-CN"))
        self._busy = True
        threading.Thread(target=self._ocr_work, args=(path, x, y), daemon=True).start()

    def _ocr_work(self, path: str, x: int, y: int):
        try:
            mode = (self.cfg.get("ocr_mode") or "ocr").lower()
            if mode == "vision" and translate.vision_ready(self.cfg):
                # 视觉模型：识别 + 翻译一步到位，本地不跑 OCR
                try:
                    out, vuse = translate.vision_translate(
                        path, self.cfg, self.cfg.get("target", "zh-CN"))
                    tok = (vuse or {}).get("total")
                    if tok:
                        usage.add(int(tok))
                    res = {"ok": True, "text": out, "provider": "vision",
                           "src": translate.script_of(out), "target": self.cfg.get("target", "zh-CN"),
                           "usage": vuse, "today": usage.today(), "elapsed": 0.0}
                    self.q.put(("result", x, y, res, "（视觉模型直接识图翻译，无原文）"))
                    return
                except Exception as e:
                    log(f"vision 失败，回退 OCR：{e}")
            text = ocr.recognize(path, engine=self.cfg.get("ocr_engine", "auto"))
            if not text.strip():
                self.q.put(("error", x, y,
                            "没识别到文字\n框紧一点，或者等画面清晰了再截"))
                return
            log(f"翻译 {len(text)} 字 script={translate.script_of(text)} "
                f"target={self.cfg.get('target')}")
            t0 = time.time()
            res = translate.translate(text, self.cfg, from_ocr=True)
            res["elapsed"] = time.time() - t0
            tok = (res.get("usage") or {}).get("total")
            if tok:
                usage.add(int(tok))
            res["today"] = usage.today()
            self.q.put(("result", x, y, res, text))
        except ocr.OcrError as e:
            self.q.put(("error", x, y, str(e)))
        except Exception as e:
            log(f"ocr error: {e}")
            self.q.put(("error", x, y, f"出错：{e}"))
        finally:
            self._busy = False

    # ------------------------------------------------------------ 翻译
    def on_bubble_click(self):
        self.translate_now(None, None)

    def translate_now(self, x=None, y=None):
        if self._busy:
            return
        if x is None or y is None:
            x, y = sys_win.cursor_pos()
        self.ov.hide_bubble()
        self._busy = True
        # 先复制选区、再弹面板：顺序反过来的话，面板上屏可能抢焦点，Ctrl+C 就打到自己身上了
        threading.Thread(target=self._work, args=(int(x), int(y)), daemon=True).start()

    def _work(self, x: int, y: int):
        try:
            if os.environ.get("HUACI_DEBUG"):
                try:
                    import win32gui, win32process
                    fg = win32gui.GetForegroundWindow()
                    log(f"前景窗口: {fg} {win32gui.GetClassName(fg)!r} "
                        f"{win32gui.GetWindowText(fg)!r} pid={win32process.GetWindowThreadProcessId(fg)[1]}")
                except Exception as e:
                    log(f"前景窗口查询失败 {e}")
            text = sys_win.copy_selection(restore=self.cfg.get("restore_clipboard", True))
            if not text:
                self.q.put(("error", x, y, "没读到选中的文字\n可能是图片文字，或该程序不允许复制"))
                return
            self.q.put(("loading", x, y))
            t0 = time.time()
            res = translate.translate(text, self.cfg)
            res["elapsed"] = time.time() - t0
            tok = (res.get("usage") or {}).get("total")
            if tok:
                usage.add(int(tok))
            res["today"] = usage.today()
            self.q.put(("result", x, y, res, text))
        except Exception as e:
            log(f"translate error: {e}")
            self.q.put(("error", x, y, f"出错：{e}"))
        finally:
            self._busy = False

    # ------------------------------------------------------------ 托盘
    def _tray_action(self, action: str):
        self.q.put(("tray", action))

    def toggle_bubble(self):
        self.cfg["bubble"] = not self.cfg.get("bubble", True)
        config.save(self.cfg)
        if self.tray:
            self.tray.set_paused(not self.cfg["bubble"])
        self.ov.toast("划词已暂停，热键仍可用" if not self.cfg["bubble"] else "划词已恢复")

    # ------------------------------------------------------------ 设置 / 退出
    def open_settings(self):
        w = self._settings_win
        if w is not None:
            try:
                if w.winfo_exists():
                    w.deiconify()
                    w.lift()
                    w.focus_force()
                    return
            except Exception:
                pass
        self._settings_win = ui.open_settings(self.root, self.ov, self.cfg,
                                              self._on_saved, on_quit=self.quit)

    def _on_saved(self, cfg: dict):
        self.cfg = cfg
        config.save(cfg)
        self.ov.cfg = cfg
        if self.tray:
            self.tray.set_paused(not cfg.get("bubble", True))
        self.ov.toast("已保存")

    def intro(self):
        self.ov.toast("划词译已就绪 · 划词点气泡 · Ctrl+Alt+S 截屏翻译")

    def quit(self):
        try:
            config.save(self.cfg)
        finally:
            try:
                if self.tray:
                    self.tray.stop()
                    time.sleep(0.12)
            except Exception:
                pass
            try:
                self.root.quit()
                self.root.destroy()
            except Exception:
                pass
        os._exit(0)

    # ------------------------------------------------------------ 运行
    def run(self):
        if self.demo:
            self.root.after(300, self._demo_show)
        try:
            self.root.mainloop()
        except Exception as e:
            log(f"mainloop 退出: {e!r}")
            raise

    def _demo_show(self):
        sample = ("DeepSeek Harness is a local-first agent runtime. It keeps your "
                  "workspace, plugins and model routes under one roof.")
        self.ov.show_bubble(700, 420)
        self.ov.show_loading(700, 420, "en", "zh-CN")
        res = translate.translate(sample, self.cfg)
        res.setdefault("elapsed", 0.42)
        self.root.after(400, lambda: self.ov.show_result(700, 420, res, sample))


# ---------------------------------------------------------------- 自检
def selftest() -> int:
    ok = True
    print("== 环境 ==")
    print("Python", sys.version.split()[0], "| DPI scale", sys_win.dpi_scale())
    print("剪贴板文本:", repr((sys_win.clipboard_text() or "")[:40]))

    print("\n== 剪贴板往返 ==")
    print("写入 ->", sys_win.set_clipboard_text("huaci一测"), "读回 ->",
          repr(sys_win.clipboard_text()))

    print("\n== 全局钩子 ==")
    h = sys_win.GlobalHooks(lambda e: False)
    h.start()
    time.sleep(0.4)
    print("鼠标钩子:", "OK" if h.mouse_ok else "失败", "| 键盘钩子:", "OK" if h.keyboard_ok else "失败")
    ok = ok and h.mouse_ok and h.keyboard_ok

    print("\n== 翻译 ==")
    cfg = config.load()
    for text in ["hello world", "photosynthesis"]:
        r = translate.translate(text, {**cfg, "provider": "google"})
        print(f"  google   {text!r} -> {r.get('text', r.get('error'))!r} "
              f"({r.get('src')}->{r.get('target')})")

    print("\n== 依赖 ==")
    import requests, PIL  # noqa
    print("requests", requests.__version__, "| pillow", PIL.__version__)
    print("\n自检结果:", "通过" if ok else "有问题")
    return 0 if ok else 1


def notify_already_running():
    """已经有一个实例在跑时，弹一句提示，免得用户以为启动失败了（pythonw 没有控制台）。"""
    import tkinter as tk
    r = tk.Tk()
    r.withdraw()
    ov = ui.Overlay(r, config.load())
    ov.toast("划词译已经在运行了", ms=1500)
    r.after(1900, r.destroy)
    r.mainloop()


def main():
    args = sys.argv[1:]
    _redirect_streams()
    sys_win.set_dpi_aware()
    if "--selftest" in args:
        sys.exit(selftest())

    demo = "--demo" in args
    if not demo:
        _, first = sys_win.acquire_single_instance()
        if not first:
            try:
                notify_already_running()
            except Exception:
                pass
            return 0
    App(demo=demo).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
