# -*- coding: utf-8 -*-
"""安装「快捷键启动」：在开始菜单建一个带全局热键的快捷方式。

Windows 的快捷方式自带 Hotkey 属性，这个热键由 Explorer 处理，
所以即使程序没在运行也能把程序拉起来。

用法：python tools/install_hotkey.py [热键]
默认 CTRL+ALT+H
"""
import os
import sys

import win32com.client

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(HERE, "app.py")
ICON = os.path.join(HERE, "assets", "huaci.ico")
NAME = "划词译.lnk"


def pythonw() -> str:
    exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return exe if os.path.exists(exe) else "pythonw.exe"


def start_menu() -> str:
    sh = win32com.client.Dispatch("WScript.Shell")
    return os.path.join(sh.SpecialFolders("StartMenu"), "Programs")


def main():
    hotkey = sys.argv[1] if len(sys.argv) > 1 else "CTRL+ALT+H"
    lnk = os.path.join(start_menu(), NAME)

    sh = win32com.client.Dispatch("WScript.Shell")
    sc = sh.CreateShortcut(lnk)
    sc.TargetPath = pythonw()
    sc.Arguments = f'"{APP}"'
    sc.WorkingDirectory = HERE
    sc.IconLocation = ICON
    sc.Description = "划词译 · Windows 全局划词翻译"
    sc.WindowStyle = 1
    sc.Hotkey = hotkey
    sc.Save()

    print("快捷方式:", lnk)
    print("目标:", sc.TargetPath, sc.Arguments)
    print("热键:", sc.Hotkey)
    return 0


if __name__ == "__main__":
    sys.exit(main())
