# 划词译 · huaci

[![check](https://github.com/Rageer0518/huaci/actions/workflows/check.yml/badge.svg)](https://github.com/Rageer0518/huaci/actions/workflows/check.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-2F6FEB.svg)](LICENSE) [![Platform](https://img.shields.io/badge/platform-Windows-0078D4.svg)](#)

**在屏幕任意位置划词，点一下小气泡，就地翻译。**

不绑定任何软件——浏览器、PDF、Word、记事本、聊天窗口都能用。打开即用，不需要注册，默认也不需要 API Key。

<p align="center">
  <img src="docs/demo.gif" width="760" alt="选中 → 气泡 → 面板">
</p>

<p align="center">
  <img src="docs/screenshot-bubble.png" width="404" alt="浅色页面上的气泡">
  <img src="docs/screenshot-dark.png" width="404" alt="深色界面上的气泡">
</p>

Windows 10 / 11 · [MIT](LICENSE) · [English](README.en.md)

## 下载

- **免安装便携版（推荐）** → [huaci-portable-v1.3.8-win64.zip](https://github.com/Rageer0518/huaci/releases/download/v1.3.8/huaci-portable-v1.3.8-win64.zip)
  解压后双击 `启动划词译.vbs`，**不需要安装 Python**（约 20 MB）
- **从源码运行** → `pip install -r requirements.txt`，然后双击 `启动.vbs`


---

## 为什么又造一个

市面上的划词翻译大致两类：浏览器插件（离不开浏览器）和全家桶（一个翻译功能绑一整套软件）。

这个只做一件事，并且做得足够薄：

- **任何程序**：不注入任何应用，靠系统级钩子 + 模拟 Ctrl+C 读选区
- **零配置可用**：默认走免密钥的 Google 接口，装完就能翻
- **想更好就接模型**：填一个 DeepSeek Key，或任何 OpenAI 兼容端点（通义、Kimi、本地 Ollama…）
- **不打扰**：不抢焦点、不常驻任务栏、不弹通知

## 特性

| | |
| --- | --- |
| 全局划词 | 选中文字→旁边浮出小气泡→点一下出译文 |
| 全局热键 | `Ctrl+Shift+T` 直接翻译当前选区，不依赖气泡 |
| 截屏翻译 | `Ctrl+Alt+S` 框选任意区域，OCR 后翻译——图片、视频、游戏里的字也能翻 |
| 多引擎 | Google（免密）/ 任意 OpenAI 兼容 LLM / MyMemory 兜底 |
| 用量透明 | 面板底栏显示本次 tokens、耗时、以及今日累计 |
| 自动语向 | 中文原文自动翻成英文，英文翻成中文 |
| 四种气泡 | 浅/深 × 文字胶囊/图标圆点，`bubble_style` 一行切换 |
| 纯 Python | 无 Electron、无 Qt、无 WebView；界面 60 KB |

## 快速开始

需要 Windows 10/11 与 Python 3.10+：

```bash
git clone https://github.com/Rageer0518/huaci.git
cd huaci
pip install -r requirements.txt
copy config.example.json config.json
```

双击 **`启动.vbs`** 即可（无黑框后台常驻）。也可以 `pythonw app.py`。

**开机自启**（可选）：双击 `autostart_on.vbs` 安装，`autostart_off.vbs` 卸载。

## 用法

1. 在任意窗口里用鼠标选中文字
2. 松开鼠标，选区旁边浮出一个小气泡
3. 点它 → 译文面板就地弹出

| 热键 | 作用 |
| --- | --- |
| `Ctrl+Shift+T` | 翻译当前选中的文字 |
| `Ctrl+Shift+O` | 打开设置 |
| `Ctrl+Shift+Q` | 退出 |
| `Esc` | 关闭面板 |
| `Ctrl+Alt+S` | 截屏翻译（框选一块区域，OCR 后翻译） |
| `Ctrl+Alt+H` | **启动程序**（程序没在跑时也能用） |

这个热键要先装一次：双击 **`安装快捷键.vbs`**（便携版也能用）。

面板可拖动，「复制」拿译文，点面板外自动收起；点 **「钉住」** 之后就不会被点走了，
适合对着把译文抄到别处的场景。

> `Ctrl+Shift+*` 这几个热键是**程序运行时自己注册**的，程序没跑就没人监听。
> `Ctrl+Alt+H` 不一样——它挂在 Windows 开始菜单的快捷方式上，由资源管理器处理，
> 所以能把你从「程序没开」的状态里拉起来。重装/改键：
> 装一次就行：双击根目录的 **`安装快捷键.vbs`**。想换键：
> `powershell -ExecutionPolicy Bypass -File tools\install_hotkey.ps1 -Hotkey "CTRL+ALT+F"`。

## 配置

设置界面（`Ctrl+Shift+O`）会写进 `config.json`，也可以直接改文件：

| 键 | 说明 |
| --- | --- |
| `provider` | `google` / `llm` / `mymemory` |
| `target` | `zh-CN` `en` `ja` `ko` … |
| `auto_swap` | 中文原文自动翻英文 |
| `bubble` | 划词后是否显示气泡 |
| `bubble_style` | `pill_light` `pill` `dot_light` `dot` |
| `bubble_need_ibeam` | 只在文本光标处开始的拖拽才弹气泡（防拖窗口误触） |
| `restore_clipboard` | 读完选区后还原剪贴板 |
| `tray` | 是否显示任务栏托盘图标（默认关） |
| `llm.api_key` | `provider=llm` 时必填；不填会自动退回 Google |

四种气泡造型（`pill_light` / `pill` / `dot_light` / `dot`）：

![气泡造型](docs/bubble-styles.png)

### 接自己的模型

`provider` 选 `llm`，填 `api_key` 与 `base_url`（默认 `https://api.deepseek.com`）、`model`（默认 `deepseek-chat`）。任何 OpenAI 兼容 `/chat/completions` 端点都行。

单词或短语会自动走「词典式」提示词，返回音标、词性、释义和例句。

## 工作原理

三个不太显然、但决定成败的设计决定：

1. **用模拟 Ctrl+C 读选区，而不是 UI Automation。**
   UIA 只在部分程序里能读到选中文本，PDF 阅读器和不少老软件读不到；Ctrl+C 是唯一在几乎所有程序里都成立的办法。代价是短暂占用剪贴板，所以读完立刻还原。
   热键触发时要先等用户松开修饰键——否则 `Ctrl+Shift+T` 时按着的 Shift 会让注入的 Ctrl+C 变成 Ctrl+Shift+C，多数程序不认。

2. **所有浮窗都是不抢焦点的窗口（`WS_EX_NOACTIVATE`）。**
   否则面板一上屏就夺走前台焦点，源程序的选区清除，紧接着的 Ctrl+C 就打到自己身上了。

3. **点气泡的那一下会被全局钩子吃掉。**
   不吞掉的话点击会穿透到下方的源窗口，源窗口一收到点击就会清掉选区。气泡点击因此由钩子按坐标判定，而不是靠窗口事件。

气泡本身是**分层窗口**（`UpdateLayeredWindow`）贴一张 PIL 渲染的位图：它要的是**预乘 alpha** 的 BGRA，传直通 alpha 会在半透明像素外露出白雾——这是本项目踩过最隐蔽的一个坑。

## 已知限制

- **管理员权限窗口**（任务管理器等）不响应普通进程的 Ctrl+C，这是 Windows 的 UIPI 限制。
- **图片里的文字**读不到，那不是"选中"。需要 OCR 的话可在此基础上加。
- 剪贴板会被短暂占用再还原；剪贴板历史工具可能记录到中间那条。
- 少数自绘界面的程序（部分游戏、UWP）不认模拟 Ctrl+C。
- 目前仅 Windows。macOS 需要另一套（AX API）实现。

## 开发

```bash
python app.py --selftest       # 自检：钩子、剪贴板、翻译接口
python app.py --demo           # 只看界面，不装钩子
python tools/e2e.py            # 真机联调：拖选→气泡→点击→面板
python tools/make_screenshots.py   # 重新生成 README 截图
python tools/make_icon.py      # 重新生成图标
python tools/bubble_preview.py # 四种气泡造型对比图
python tools/release.py 1.2.3 "修了什么"   # 一键发版：改版本号→打包→自检→提交→tag→Release
```

调试日志：设 `HUACI_DEBUG=1` 后启动，事件写入 `huaci.log`。

### 目录

```
app.py        主程序：事件分发、热键、单实例
sys_win.py    Win32 底层：全局钩子、模拟 Ctrl+C、剪贴板、DPI
bubble.py     划词气泡（分层窗口，逐像素透明）
ui.py         翻译面板 / 设置窗 / 提示条
translate.py  翻译引擎与提示词
tray.py       可选的任务栏托盘图标
usage.py      每日 token 统计
config.py     配置读写
```

## 贡献

Issue 和 PR 都欢迎。改 UI 之前建议先看 `tools/bubble_preview.py` 和 `tools/make_screenshots.py`，能直接出效果图。

## License

[MIT](LICENSE)
