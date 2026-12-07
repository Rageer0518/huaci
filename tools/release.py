# -*- coding: utf-8 -*-
"""一键发版：改版本号 → 重打便携包 → 自检 → 提交 → 打 tag → 建 Release → 传 zip。

用法：
    python tools/release.py 1.2.2 "修复 XX" "新增 YY"
    python tools/release.py 1.2.2 --dry-run          # 只做检查，不提交不推送
    python tools/release.py 1.2.2 "说明" --no-upload # 只提交推送，不传 zip

前提：
  * 便携版的骨架（内置 Python 运行时）放在仓库同级的 build/huaci-portable/，
    路径可以用 --portable-dir 指定；
  * 本机装有 git-credential-manager（推送和调 API 都用它），脚本会自动找。
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(ROOT)
DEFAULT_PORTABLE = os.path.join(WORKSPACE, "build", "huaci-portable")

RUNTIME_FILES = [
    "app.py", "sys_win.py", "translate.py", "ui.py", "bubble.py",
    "tray.py", "usage.py", "config.py", "config.example.json", "LICENSE",
    "ocr.py", "capture.py",
]
# 运行时要用到的资源脚本
EXTRA_FILES = [("tools/ocr.ps1", "tools/ocr.ps1")]
# 便携版特有的启动器留在骨架里；仓库里只有共享的安装器
LAUNCHERS = ["安装快捷键.vbs"]
PORTABLE_ONLY = ["启动划词译.vbs", "使用说明.txt"]
GCM_DIR = r"C:\Program Files\Git\mingw64\bin"


# ---------------------------------------------------------------- 小工具
def log(*a):
    print(*a, flush=True)


def run(cmd, cwd=ROOT, check=True, env=None, capture=True):
    e = dict(os.environ)
    if os.path.isdir(GCM_DIR):
        e["PATH"] = GCM_DIR + os.pathsep + e.get("PATH", "")
    if env:
        e.update(env)
    e.setdefault("PYTHONIOENCODING", "utf-8")
    p = subprocess.run(cmd, cwd=cwd, env=e, shell=isinstance(cmd, str),
                       capture_output=capture, text=True,
                       encoding="utf-8", errors="replace")
    if check and p.returncode != 0:
        log((p.stdout or "")[-800:])
        log((p.stderr or "")[-800:])
        raise SystemExit(f"命令失败({p.returncode}): {cmd}")
    return p


def git(*args, check=True):
    return run(["git", *args], check=check)


def read_version():
    s = open(os.path.join(ROOT, "ui.py"), encoding="utf-8").read()
    m = re.search(r'^VERSION = "([\d.]+)"', s, re.M)
    return m.group(1) if m else None


# ---------------------------------------------------------------- 各步骤
def check_clean():
    p = git("status", "--porcelain", check=False)
    dirty = [ln for ln in p.stdout.splitlines() if ln.strip()]
    if dirty:
        log("!! 工作区不干净，先提交或 stash：")
        for ln in dirty[:12]:
            log("   ", ln)
        raise SystemExit(1)


def bump_version(new: str, old: str):
    p = os.path.join(ROOT, "ui.py")
    s = open(p, encoding="utf-8").read()
    s2 = re.sub(r'^VERSION = "[\d.]+"', f'VERSION = "{new}"', s, count=1, flags=re.M)
    if s2 == s:
        raise SystemExit("没找到 ui.py 里的 VERSION")
    open(p, "w", encoding="utf-8").write(s2)
    log(f"版本号 {old} → {new}")

    # README 里的下载链接跟着走
    for name in ("README.md", "README.en.md"):
        q = os.path.join(ROOT, name)
        t = open(q, encoding="utf-8").read()
        t2 = t.replace(f"v{old}", f"v{new}")
        if t2 != t:
            open(q, "w", encoding="utf-8").write(t2)
            log(f"  {name} 链接已更新")


def build_portable(portable_dir: str, version: str) -> str:
    if not os.path.isdir(os.path.join(portable_dir, "python")):
        raise SystemExit(f"便携版骨架不完整（缺 python/）：{portable_dir}")

    log("组装便携版…")
    for name in RUNTIME_FILES:
        shutil.copy2(os.path.join(ROOT, name), os.path.join(portable_dir, name))
    for name in LAUNCHERS:
        shutil.copy2(os.path.join(ROOT, name), os.path.join(portable_dir, name))
    for name in PORTABLE_ONLY:          # 只检查存在，不从仓库拷
        if not os.path.exists(os.path.join(portable_dir, name)):
            raise SystemExit(f"便携版骨架缺 {name}")
    shutil.copy2(os.path.join(ROOT, "README.md"),
                 os.path.join(portable_dir, "使用说明.md"))
    shutil.copytree(os.path.join(ROOT, "assets"),
                    os.path.join(portable_dir, "assets"), dirs_exist_ok=True)
    os.makedirs(os.path.join(portable_dir, "tools"), exist_ok=True)
    shutil.copy2(os.path.join(ROOT, "tools", "install_hotkey.ps1"),
                 os.path.join(portable_dir, "tools", "install_hotkey.ps1"))
    for src, dst in EXTRA_FILES:
        target = os.path.join(portable_dir, dst)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, src), target)

    # 瘦身：删掉运行时用不到的 Tcl/Tk 附属文件、pywin32 冗余模块、Pillow 插件、标准库
    log("瘦身…")
    slim = os.path.join(ROOT, "tools", "slim.py")
    if os.path.exists(slim):
        run([sys.executable, slim, portable_dir], check=False)

    # 打包前先自检，别把坏包发出去
    log("跑自检…")
    p = run([os.path.join(portable_dir, "python", "python.exe"), "app.py", "--selftest"],
            cwd=portable_dir, check=False)
    if "通过" not in (p.stdout or ""):
        log((p.stdout or "")[-600:])
        raise SystemExit("便携版自检没通过，已中止")

    # 自检会生成 config.json 和 __pycache__，清理必须放在自检之后
    for junk in ("config.json", "usage.json", "huaci.log", "dbg.out"):
        try:
            os.remove(os.path.join(portable_dir, junk))
        except FileNotFoundError:
            pass
    for dirpath, dirnames, _ in os.walk(portable_dir):
        for d in list(dirnames):
            if d == "__pycache__":
                shutil.rmtree(os.path.join(dirpath, d), ignore_errors=True)
                dirnames.remove(d)

    out = os.path.join(WORKSPACE, "build", f"huaci-portable-v{version}-win64.zip")
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for dirpath, _, filenames in os.walk(portable_dir):
            for fn in filenames:
                full = os.path.join(dirpath, fn)
                z.write(full, os.path.join("huaci", os.path.relpath(full, portable_dir)))
                n += 1
    log(f"打包完成：{out}（{n} 文件，{os.path.getsize(out)/1024/1024:.1f} MB）")
    return out


def github_api(version: str, notes: list, zip_path: str):
    log("取 GitHub 凭据…")
    e = dict(os.environ)
    if os.path.isdir(GCM_DIR):
        e["PATH"] = GCM_DIR + os.pathsep + e.get("PATH", "")
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, env=e, timeout=180,
                       encoding="utf-8", errors="replace")
    creds = dict(ln.split("=", 1) for ln in p.stdout.splitlines() if "=" in ln)
    token, user = creds.get("password", ""), creds.get("username", "")
    if not token:
        raise SystemExit("拿不到凭据（git-credential-manager 没登录？）")
    h = {"Authorization": "token " + token, "Accept": "application/vnd.github+json"}
    repo = f"{user}/huaci"

    body = "\n".join(f"- {n}" for n in notes) if notes else f"## v{version}\n\n日常更新。"
    r = requests.post(f"https://api.github.com/repos/{repo}/releases", headers=h,
                      json={"tag_name": f"v{version}", "target_commitish": "main",
                            "name": f"v{version}", "body": body,
                            "draft": False, "prerelease": False}, timeout=30)
    if r.status_code not in (200, 201):
        raise SystemExit(f"建 Release 失败 {r.status_code}: {r.text[:200]}")
    rel = r.json()
    log(f"Release 已建：{rel['html_url']}")

    if not zip_path or not os.path.exists(zip_path):
        return rel["html_url"]

    name = os.path.basename(zip_path)
    log(f"上传 {name}（{os.path.getsize(zip_path)/1024/1024:.1f} MB）…")
    with open(zip_path, "rb") as f:
        up = requests.post(
            f"https://uploads.github.com/repos/{repo}/releases/{rel['id']}/assets?name={name}",
            headers={**h, "Content-Type": "application/zip"}, data=f, timeout=900)
    if up.status_code != 201:
        raise SystemExit(f"上传失败 {up.status_code}: {up.text[:200]}")
    log("上传完成：", up.json()["browser_download_url"])
    return rel["html_url"]


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="一键发版")
    ap.add_argument("version", help="新版本号，如 1.2.2")
    ap.add_argument("notes", nargs="*", help="更新说明（每条一行）")
    ap.add_argument("--dry-run", action="store_true", help="只检查，不提交不推送")
    ap.add_argument("--no-upload", action="store_true", help="建 Release 但不传 zip")
    ap.add_argument("--portable-dir", default=DEFAULT_PORTABLE)
    args = ap.parse_args()

    new = args.version.lstrip("v")
    if not re.fullmatch(r"\d+\.\d+\.\d+", new):
        raise SystemExit("版本号要写成 x.y.z")
    old = read_version()
    log(f"当前版本 {old} → {new}")
    if old == new:
        log("版本号已是目标值，跳过 bump")

    if git("tag", "-l", f"v{new}", check=False).stdout.strip():
        raise SystemExit(f"tag v{new} 已经存在")

    check_clean()

    if args.dry_run:
        log("dry-run：检查通过，不做任何修改")
        return 0

    if old != new:
        bump_version(new, old)
    zip_path = build_portable(args.portable_dir, new)

    git("add", "-A")
    git("commit", "-m", f"chore(release): v{new}")
    git("tag", "-a", f"v{new}", "-m", f"v{new}")
    git("push", "origin", "main")
    git("push", "origin", f"v{new}")
    log("已推送 main 与 tag")

    url = github_api(new, args.notes, None if args.no_upload else zip_path)
    log("")
    log("完成 →", url)
    return 0


if __name__ == "__main__":
    sys.exit(main())
