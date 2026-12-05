# 安装「快捷键启动」：在开始菜单建一个带全局热键的快捷方式。
# 用 PowerShell 写（不依赖 Python，便携版也能直接用）。
#
# 用法：双击根目录的「安装快捷键.vbs」，或
#       powershell -ExecutionPolicy Bypass -File tools\install_hotkey.ps1 [-Hotkey "CTRL+ALT+F"]

param([string]$Hotkey = "CTRL+ALT+H")

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not $root) { $root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path) }

# 便携版用内置的 pythonw，源码版用 PATH 里的
$portable = Join-Path $root "python\pythonw.exe"
if (Test-Path $portable) {
    $py = $portable
} else {
    $cmd = Get-Command pythonw.exe -ErrorAction SilentlyContinue
    if (-not $cmd) { throw "找不到 pythonw.exe：请先安装 Python，或使用免安装便携版。" }
    $py = $cmd.Source
}

$app = Join-Path $root "app.py"
if (-not (Test-Path $app)) { throw "找不到 app.py：$app" }

$startMenu = Join-Path ([Environment]::GetFolderPath("StartMenu")) "Programs"
$lnkPath = Join-Path $startMenu "划词译.lnk"

$sh = New-Object -ComObject WScript.Shell
$sc = $sh.CreateShortcut($lnkPath)
$sc.TargetPath = $py
$sc.Arguments = '"' + $app + '"'
$sc.WorkingDirectory = $root
$icon = Join-Path $root "assets\huaci.ico"
if (Test-Path $icon) { $sc.IconLocation = $icon }
$sc.Description = "划词译 · Windows 全局划词翻译"
$sc.WindowStyle = 1
$sc.Hotkey = $Hotkey
$sc.Save()

Write-Output "快捷方式: $lnkPath"
Write-Output "目标: $py $app"
Write-Output "热键: $($sc.Hotkey)"
