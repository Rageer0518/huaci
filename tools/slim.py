# -*- coding: utf-8 -*-
"""给便携版瘦身：删掉运行时用不到的 Tcl/Tk 附属文件、pywin32 里没用的模块、
Pillow 的无关插件，以及嵌入式 Python 里用不到的标准库。

用法：python tools/slim.py <便携版目录>
重复执行是安全的。
"""
import os
import shutil
import sys
import zipfile

# ---- 整目录删除
DIRS = [
    "python/tcl/tcl8.6/tzdata",       # Tcl 的时区数据，我们不用
    "python/tcl/tcl8.6/encoding",
    "python/tcl/tk8.6/demos",
    "python/tcl/tk8.6/images",
    "python/tcl/tk8.6/msgs",          # Tk 的界面文案（我们没用 Tk 内置对话框）
    "python/tcl/tcl8.6/msgs",
    "python/tcl/tcl8.6/opt0.4",
    "python/tcl/tcl8.6/http1.0",
    "python/tcl/tcl8/8.4",
    "python/tcl/tcl8/8.5",
    "python/tcl/reg1.3",
    "python/tcl/dde1.4",
    "python/tcl/nmake",
    "python/tcl/tcloo1.0",
    "python/tcl/platform",
    "python/Lib/tkinter/test",
    "python/Lib/tkinter/tix",
    "python/Lib/site-packages/pip",
    "python/Lib/site-packages/setuptools",
    "python/Lib/site-packages/pkg_resources",
]

# ---- 单个文件删除
FILES = [
    "python/sqlite3.dll",
    "python/_sqlite3.pyd",
    "python/tcl/tclConfig.sh",
    "python/tcl/tclooConfig.sh",
    "python/Lib/tkinter/tix8.4.3",     # 有些发行版是目录
]

# ---- pywin32：只留剪贴板要用的那几个
WIN32_KEEP = {
    "win32clipboard.pyd", "win32con.py", "pywintypes312.dll",
    "pythoncom312.dll", "pywintypes.py", "win32api.pyd", "win32file.pyd",
    "win32event.pyd", "winerror.py", "win32gui.pyd", "win32process.pyd",
    "win32con", "_win32sysloader.pyd",
}

# ---- Pillow：删掉我们从不打开的格式插件
PIL_DROP = [
    "ImageQt", "ImageTk", "ImageShow", "FliImagePlugin",
    "PalmImagePlugin", "GbrImagePlugin", "ImtImagePlugin", "McIdasImagePlugin",
    "MpoImagePlugin", "PcdImagePlugin", "PsdImagePlugin", "WmfImagePlugin",
    "XVThumbImagePlugin", "IcnsImagePlugin", "SpiderImagePlugin",
    "SunImagePlugin", "TgaImagePlugin", "XbmImagePlugin", "XpmImagePlugin",
    "BlpImagePlugin", "CurImagePlugin", "DcxImagePlugin", "EpsImagePlugin",
    "FitsImagePlugin", "FtexImagePlugin", "Hdf5StubImagePlugin", "IptcImagePlugin",
    "MicImagePlugin", "MpegImagePlugin", "PdfImagePlugin", "SgiImagePlugin",
    "TarIO", "WalImageFile", "WebPImagePlugin",
]

# ---- 嵌入式 Python 的标准库里可以去掉的包（在 python312.zip 内）
STDLIB_DROP = [
    # 只删确定用不到的：启动路径（site/importlib/traceback）和网络栈一律保留
    "unittest/", "pydoc_data/", "lib2to3/", "ensurepip/", "idlelib/",
    "asyncio/", "multiprocessing/", "concurrent/", "xml/", "encodings/cp",
    "sqlite3/", "venv/", "distutils/", "xmlrpc/", "wsgiref/", "test/",
    "curses/", "turtledemo/", "turtle.py", "antigravity.py", "this.py",
    "zipapp.py", "pydoc.py", "webbrowser.py", "doctest.py",
    "tkinter/test/", "config-3", "zoneinfo/",
]


def drop(path):
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
        return True
    if os.path.exists(path):
        try:
            os.remove(path)
            return True
        except Exception:
            return False
    return False


PYWIN32_SYS_KEEP = {"pywintypes312.dll", "pythoncom312.dll"}


def slim_pywin32_sys(root):
    d = os.path.join(root, "python", "Lib", "site-packages", "pywin32_system32")
    if not os.path.isdir(d):
        return 0
    n = 0
    for f in os.listdir(d):
        if f not in PYWIN32_SYS_KEEP:
            try:
                os.remove(os.path.join(d, f))
                n += 1
            except Exception:
                pass
    return n


def slim_win32(root):
    sp = os.path.join(root, "python", "Lib", "site-packages")
    win32 = os.path.join(sp, "win32")
    if not os.path.isdir(win32):
        return 0
    removed = 0
    for dirpath, dirnames, filenames in os.walk(win32, topdown=False):
        # win32/lib 里有 pywin32_bootstrap、win32con 等纯 Python 必需件，整目录保留
        if os.path.basename(dirpath) == "lib" or os.sep + "lib" + os.sep in dirpath:
            continue
        for f in filenames:
            if f not in WIN32_KEEP:
                try:
                    os.remove(os.path.join(dirpath, f))
                    removed += 1
                except Exception:
                    pass
        for d in dirnames:
            p = os.path.join(dirpath, d)
            try:
                if not os.listdir(p):
                    os.rmdir(p)
            except Exception:
                pass
    return removed


def slim_pil(root):
    pil = os.path.join(root, "python", "Lib", "site-packages", "PIL")
    if not os.path.isdir(pil):
        return 0
    removed = 0
    for name in PIL_DROP:
        for ext in (".py", ".pyi", ".pyc"):
            if drop(os.path.join(pil, name + ext)):
                removed += 1
    return removed


def slim_stdlib_zip(root):
    """重写 python312.zip，去掉用不到的标准库。"""
    zpath = os.path.join(root, "python", "python312.zip")
    if not os.path.exists(zpath):
        return 0
    tmp = zpath + ".new"
    dropped = 0
    with zipfile.ZipFile(zpath) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            name = info.filename
            if any(name.startswith(pre) for pre in STDLIB_DROP):
                dropped += 1
                continue
            dst.writestr(info, src.read(name))
    os.replace(tmp, zpath)
    return dropped


def main(root):
    n = 0
    for rel in DIRS + FILES:
        if drop(os.path.join(root, rel)):
            n += 1
    n += slim_win32(root)
    n += slim_pywin32_sys(root)
    n += slim_pil(root)
    n += slim_stdlib_zip(root)
    print(f"瘦身完成：处理 {n} 项")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
