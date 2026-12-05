# -*- coding: utf-8 -*-
"""端到端联调（开发用）：
启动 app.py → 建一个测试窗口 → 真实鼠标拖选一段文字 → 找气泡 → 点它 → 找面板 → 截图。

用法：python tools/e2e.py
"""
import os
import subprocess
import sys
import time
import tkinter as tk

import win32api
import win32con
import win32gui
import win32process

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

TARGET_TEXT = ("The quiet hum of a well tuned machine is easy to ignore until it stops. "
               "Translation should feel the same: instant, unobtrusive, always there.")
WIN_X, WIN_Y = 260, 300
SHOT_DIR = os.path.join(HERE, "tools", "shots")


def log(*a):
    print(*a, flush=True)


def mouse_drag(x1, y1, x2, y2, steps=14, step_delay=0.012):
    win32api.SetCursorPos((x1, y1))
    time.sleep(0.08)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    for i in range(1, steps + 1):
        x = int(x1 + (x2 - x1) * i / steps)
        y = int(y1 + (y2 - y1) * i / steps)
        win32api.SetCursorPos((x, y))
        time.sleep(step_delay)
    time.sleep(0.06)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


def click(x, y):
    win32api.SetCursorPos((x, y))
    time.sleep(0.08)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.05)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


def find_windows(exclude_pids):
    """返回 [(hwnd, cls, rect, pid)]，只保留可见的顶层窗口。"""
    out = []

    def cb(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return
        try:
            cls = win32gui.GetClassName(hwnd)
            rect = win32gui.GetWindowRect(hwnd)
            pid = win32process.GetWindowThreadProcessId(hwnd)[1]
        except Exception:
            return
        if pid in exclude_pids:
            return
        w, h = rect[2] - rect[0], rect[3] - rect[1]
        if w <= 0 or h <= 0:
            return
        out.append((hwnd, cls, rect, pid))

    win32gui.EnumWindows(cb, None)
    return out


def main():
    os.makedirs(SHOT_DIR, exist_ok=True)
    attach = "--attach" in sys.argv       # 对着已经在跑的实例测（便携版验证用）
    app = None
    if not attach:
        app = subprocess.Popen([sys.executable, os.path.join(HERE, "app.py")], cwd=HERE)
        log("app pid", app.pid)
        time.sleep(2.5)
        if app.poll() is not None:
            log("!! app 已退出，退出码", app.returncode)
            return 1

    root = tk.Tk()
    root.title("e2e 测试目标")
    root.geometry(f"760x240+{WIN_X}+{WIN_Y}")
    root.attributes("-topmost", True)
    tk.Label(root, text="↓ 用鼠标从这行前面拖到后面", bg="#fffbe6",
             font=("Microsoft YaHei UI", 11)).pack(fill="x")
    txt = tk.Text(root, font=("Microsoft YaHei UI", 13), height=6, wrap="word",
                  padx=12, pady=10)
    txt.pack(fill="both", expand=True)
    txt.insert("1.0", TARGET_TEXT)
    root.update()
    root.lift()
    root.focus_force()
    root.update()
    time.sleep(0.4)

    # 文本区域在窗口内的大致位置
    x1, y1 = WIN_X + 40, WIN_Y + 110
    x2, y2 = WIN_X + 600, WIN_Y + 130

    state = {}

    def step_hotkey():
        root.update()
        txt.tag_add("sel", "1.0", "end-1c")
        t_ = txt
        t_.focus_force()
        root.update()
        try:
            hwnd = int(root.frame(), 16)
            win32gui.SetForegroundWindow(hwnd)
            root.update()
            log("→ 前台:", win32gui.GetForegroundWindow() == hwnd, "|", win32gui.GetWindowText(win32gui.GetForegroundWindow()))
        except Exception as e:
            log("置前台失败", e)
        log("→ 发送 Ctrl+Shift+T")
        win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
        win32api.keybd_event(win32con.VK_SHIFT, 0, 0, 0)
        win32api.keybd_event(ord("T"), 0, 0, 0)
        time.sleep(0.05)
        win32api.keybd_event(ord("T"), 0, win32con.KEYEVENTF_KEYUP, 0)
        win32api.keybd_event(win32con.VK_SHIFT, 0, win32con.KEYEVENTF_KEYUP, 0)
        win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)
        root.after(3000, step_check_panel)

    def step_drag():
        log("→ 模拟拖选", (x1, y1), "->", (x2, y2))
        # 先移过去并让事件循环跑一会儿：目标窗口处理了鼠标移动，光标才会变成 I 型，
        # 程序那边的"是否文本区"判断才成立（真实使用中这个条件本来就满足）。
        win32api.SetCursorPos((x1, y1))
        root.after(450, step_press)

    def step_press():
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        step_move(1, 14)

    def step_move(i, n):
        if i > n:
            win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
            root.after(900, step_find_bubble)
            return
        win32api.SetCursorPos((int(x1 + (x2 - x1) * i / n),
                               int(y1 + (y2 - y1) * i / n)))
        root.after(15, lambda: step_move(i + 1, n))

    def step_find_bubble():
        root.update()
        rng = txt.tag_ranges("sel")
        log("→ 拖拽后 sel:", rng, repr(txt.get("sel.first", "sel.last")) if rng else "")
        wins = find_windows({os.getpid()})
        bubbles = [w for w in wins if 20 <= (w[2][2] - w[2][0]) <= 180
                   and 20 <= (w[2][3] - w[2][1]) <= 90]
        log("→ 小窗口候选:", [(c, r) for _, c, r, _ in bubbles][:6])
        if not bubbles:
            log("!! 没有找到气泡")
            state["fail"] = True
            root.after(200, finish)
            return
        state["bubble"] = bubbles[0]
        bx = (bubbles[0][2][0] + bubbles[0][2][2]) // 2
        by = (bubbles[0][2][1] + bubbles[0][2][3]) // 2
        log("→ 点击气泡", (bx, by))
        root.update()
        log("→ 点击前 sel:", txt.tag_ranges("sel"))
        click(bx, by)
        root.update()
        log("→ 点击后 sel:", txt.tag_ranges("sel"))
        root.after(2600, step_check_panel)

    def step_check_panel():
        wins = find_windows({os.getpid()})
        panels = [w for w in wins if 380 <= (w[2][2] - w[2][0]) <= 520]
        log("→ 面板候选:", [(c, r) for _, c, r, _ in panels][:4])
        if not panels:
            log("!! 没有找到翻译面板")
            state["fail"] = True
        else:
            state["panel"] = panels[0]
        try:
            from PIL import ImageGrab
            p = os.path.join(SHOT_DIR, "e2e_result.png")
            ImageGrab.grab(all_screens=True).save(p)
            log("→ 截图", p)
        except Exception as e:
            log("截图失败", e)
        root.after(300, finish)

    def finish():
        try:
            root.destroy()
        except Exception:
            pass
        if app is None:
            os._exit(1 if state.get("fail") else 0)
        try:
            app.terminate()
            app.wait(timeout=5)
        except Exception:
            try:
                app.kill()
            except Exception:
                pass
        log("== 结果:", "失败" if state.get("fail") else "成功",
            "| 气泡:", state.get("bubble", [None])[0],
            "| 面板:", state.get("panel", [None])[0])
        os._exit(1 if state.get("fail") else 0)

    if "--hotkey" in sys.argv:
        root.after(300, step_hotkey)
    else:
        root.after(300, step_drag)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
