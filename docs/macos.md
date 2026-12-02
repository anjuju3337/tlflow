# macOS 移植说明

这份文档只讲**这台机器上**跑和 Windows 版本的差别。README 里的 Windows 用法没有改动，
仍然适用于原版；两边共用同一套 Python 代码、同一个 `.jsx` 脚本、同一套工作区结构。

改动集中在 `src/tlflow/cli.py`（驱动 Photoshop 的那一层）和 `src/tlflow/onboard.py`
（自检与一键流程里同样在驱动 Photoshop 的几处）。调色/配乐/滤镜的算法模块
（`grade.py` / `profiles.py` / `music.py` / `filter_web.py` / `grade_web.py`）没动，
唯一的例外是 `grade.py` 里那行中文字体路径（见第 7 节）。

---

## 1. 驱动 Photoshop：COM → AppleScript

| | Windows（原版） | macOS（本移植） |
|---|---|---|
| 探测版本 | `New-Object -ComObject Photoshop.Application` → `.Version` | `osascript -e 'tell application "…" to get version'` |
| 执行脚本 | `$ps.DoJavaScriptFile('job.jsx')` | `osascript -e 'tell application "…" to do javascript file "…"'` |
| 等待方式 | COM 调用同步阻塞，脚本跑完才返回 | 同一个 Apple Event，同样同步阻塞到脚本结束 |
| 进度日志 | 同一个 `/tmp` 下 `tlflow_render.log`，Python 轮询 | 完全一致 |

语义是对齐的：**同一个 `tlflow_job.jsx`、同一次同步等待、同一份日志文件**。
`render` 的断点续跑、`SKIP`/`OK`/`ERR` 统计、`DONE` 缺失即判定"渲染被中断"的逻辑都没变。

实现要点：

* **App 名自动发现。** 不再写死 `Adobe Photoshop 2020`。先看环境变量
  `TLFLOW_PS_APP`，再扫 `/Applications` 和 `~/Applications`（包括 Adobe 的
  `/Applications/Adobe Photoshop 2026/Adobe Photoshop 2026.app` 这种套一层目录的安装），
  年份新的优先。本机认到的是 **Adobe Photoshop 2026 / 27.2.0**。
  指定别的版本：`export TLFLOW_PS_APP="Adobe Photoshop 2024"`。
* **Apple Event 超时。** Photoshop 的 AppleScript 默认事件超时只有 2 分钟，
  批渲几百帧必然超过，会让 `osascript` 提前报 `-1712`，而 JS 其实还在 PS 里跑
  （看着像"渲染被中断"，实际没中断）。所以调用包在
  `with timeout of 86400 seconds … end timeout` 里。
* **日志编码。** 中文系统的 ExtendScript 按 GB18030 写文件，Python 直接按 UTF-8 读会把
  `应为相对于现有文件/文件夹的参考` 这种报错读成乱码。现在按 UTF-8 → GB18030 → Latin-1
  依次尝试解码，报错可读。

## 2. ffmpeg

`find_ffmpeg()` 在 macOS 上按这个顺序找：

1. `$FFMPEG`
2. `/opt/homebrew/bin/ffmpeg`（brew 装的原生位置，本机就是它）
3. `/usr/local/bin/ffmpeg`、`/opt/local/bin/ffmpeg`（Intel brew / MacPorts）
4. `PATH` 里的 `ffmpeg`

Windows 原来的候选（LRTimelapse 自带、同目录 `ffmpeg.exe`）保留在非 macOS 分支里。

## 3. 把 RAW 放进工作区的三种方式

原版用 `os.link()`（Windows 硬链接）。现在统一走 `link_file()`，由
`TLFLOW_LINK_MODE` 决定，**默认 `hardlink`，失败自动退化成复制**。

| 模式 | 说明 |
|---|---|
| `hardlink`（默认） | 同盘零拷贝。素材和 `~/Movies/tlflow_work` 不在同一块盘时自动退化为复制 |
| `copy` | 老老实实复制，最占空间也最稳 |
| `symlink` | 只建符号链接。**macOS 上不要用**，见下 |

> **为什么默认不是 symlink：** 实测 macOS 的 Photoshop 打不开符号链接形式的 RAW。
> 同一张 DNG，真实路径 `app.open()` 成功，符号链接路径直接报错
> `应为相对于现有文件/文件夹的参考`（ExtendScript 错误号 1233）。硬链接是正常的
> 目录项，PS 照常打开，且 ACR 读的是工作区里同名 `.xmp`（已用 ±2EV 对照渲染验证：
> 0EV 平均亮度 0.69，+2EV 0.95，说明 sidecar 确实生效）。
> `symlink` 保留成选项，只为"只想摆结构、不打算让 PS 真开图"这类场景。

工作区默认位置也改了：macOS 用 `~/Movies/tlflow_work/<素材名>_<hash6>`，
可用 `TLFLOW_WORK_ROOT` 覆盖（素材在外置盘、想省掉复制时，把它指到那块盘上）。

## 4. RAW 扩展名

原版把 `*.RAF` 写死在两处（`render` 找文件、`assemble` 校验）和 `.jsx` 的
`replace(/\.RAF$/i, ".jpg")` 里，等于只认富士。现在统一用 `RAW_EXTS`（几十种，
大小写不限）：CR2/CR3/NEF/ARW/ORF/RW2/DNG/RAF/3FR/IIQ/X3F… 混装也能跑，
`.xmp` 旁车文件不会被当成素材。

## 5. 目录与提示

* 打开的步骤提示改成 `python3 -m tlflow …`（macOS 上没有 `python` 这个命令）。
* `onboard.py` 里"记住上次用过的文件夹"从 `%APPDATA%` 改到
  `~/Library/Application Support/tlflow/last_dir.txt`。
* `doctor` 的 ffmpeg 提示改成 `brew install ffmpeg`。
* 一键流程里"用 Camera Raw 打开首帧让你调色"这一步同样改成 AppleScript：
  `tell application "Adobe Photoshop 2026" to open POSIX file "…"`，
  拿到 `.xmp` 之后再 `close front document saving no` 把文档关掉。

---

## 6. 本机实测

素材：3 张真实 RAW（Canon EOS R10 `.CR3`、Sony ILME-FX2 `.ARW`、Sigma fp `.DNG`，
public domain 样本），放在同一个目录里。

```
python3 -m tlflow doctor                     # 全部通过，PS 27.2.0 / ffmpeg 8.1.1
python3 -m tlflow prepare --src <素材目录> --ev 0.3:-0.3
    → 3 帧，1 个硬链接，曝光 0.30 → -0.30 EV
python3 -m tlflow render --work ~/Movies/tlflow_work/<ws> --limit 1
    → Photoshop 27.2.0  渲染 1 帧；OK 0 IMG_0001.jpg 7.6；新渲 1 跳过 0 失败 0
python3 -m tlflow render --work ~/Movies/tlflow_work/<ws>
    → 3/3 帧，约 5 秒/帧，失败 0（再跑一次：新渲 0，跳过 3）
python3 -m tlflow assemble --work ~/Movies/tlflow_work/<ws> --width 1920
    → 1920×1280 h264 mp4，yuv420p，ICC 已由 PS 嵌入并转换到 sRGB
```

出图核对：长边 5824、内嵌 ICC、JPEG 约 10 MB/帧（与 Windows 版参数一致）。

单元测试：`pytest tests/` 10 项通过。原来的
`test_frames_in_filters_raf` 在写 `a.RAF` / `b.raf` 之后断言只剩 `a.raf`，
和它自己的注释矛盾（两个都是合法 RAW，任何平台都该返回两个），这里顺手改成正确断言，
并补了 sidecar 过滤、GB18030 日志、`link_file` 三项。

---

## 7. 已知差异 / 没做的地方

* **滤镜（相机配置文件）**：`profiles.py` 的 exiftool 查找仍写着 Windows 的
  `C:\Program Files\LRTimelapse*`，按你的要求没改。本机没装 exiftool，所以
  `detect_camera()` 返回空 → 相机名不显示，“拍摄时的胶片模拟”也识别不到；
  Adobe 系的配置文件列表是静态的，选项照常可选、名字也会写进 xmp。
  想让它认机身：`brew install exiftool`（代码会退化到 `shutil.which`）。
  另外实测：本机 ACR 27.2 对 `crs:CameraProfile` 里它认不得的名字会静默回落到默认
  （同一帧上 `Adobe Monochrome` 没出黑白，而曝光 / 饱和度改动都生效）。
  这跟平台无关（写 xmp 的是同一段代码），所以滤镜还是建议先在 Camera Raw 里
  真调好一帧存成 `.xmp`，拿来当 `--look` 基底，比靠配置文件名字更可靠。
* **调色向导字体（`grade.py`，只改了 FONT 这一行）**：原来是写死的
  `C:\Windows\Fonts\msyh.ttc`。现在 Windows 仍用雅黑，macOS 按
  `PingFang.ttc` → `STHeiti Medium.ttc` → `Songti.ttc` 依次找。
  本机没有 PingFang.ttc，实际落到 `STHeiti Medium`，九宫格上的中文渲染正常
  （已肉眼核对出图）；没装中文字体的极端情况下仍会落到 PIL 默认字体，不崩。
* **窗口版**：`app.py` 已移植（配置路径、访达打开目录、等宽字体），`launcher.py`
  兼作 .app 入口，打包流程见第 9 节。注意：系统自带 `python3` 的 Tk 只有 8.5，
  在新版 macOS 上能起窗口但控件一片空白（实测），所以只能拿
  `brew install python@3.13 python-tk@3.13`（Tk 9.1）来构建。
* **单实例**：Photoshop 同时只有一个实例，渲染期间别手动操作 PS，也别关它——
  和原版的约束一样（脚本不弹任何对话框，`displayDialogs = NO`）。
* **睡眠**：长时间批渲要保证机器不睡眠，`caffeinate -i python3 -m tlflow render …`。
* **首次自动化授权**：第一次用 `osascript` 控制 Photoshop 时，macOS 可能弹
  "允许控制 Photoshop"的授权框（系统设置 → 隐私与安全性 → 自动化）。允许一次即可。

## 8. 打包：延时出片.app / dmg

```bash
brew install python@3.13 python-tk@3.13   # 只是构建依赖
bash macos/build_dmg.sh

# 产物
dist/延时出片.app                              # 49 MB，自带 Python/Tk/numpy/Pillow
dist/tlflow-0.1.0-macos-arm64.dmg              # 24 MB
dist/…sha256                                   # 发布时附上
```

脚本做的事（`macos/build_dmg.sh`）：

1. 检查构建用 Python 的 Tk ≥ 8.6（否则窗口一片空白，见第 7 节）；
2. 在 `build/venv` 建虚拟环境装 numpy / Pillow / pyinstaller；
3. 用 `docs/images/hero.jpg` 生成 `macos/tlflow.icns`，再按 `macos/tlflow.spec`
   （PyInstaller）打成 `延时出片.app`：窗口程序、不进沙盒、无终端窗口；
4. adhoc 签名（`codesign -s - --options runtime --entitlements macos/entitlements.plist`），
   entitlements 里开了 `com.apple.security.automation.apple-events`（驱动 PS 必需）和
   `disable-library-validation`（打包进来的 dylib 与主程序不同签名）；
5. 组装 dmg：App + `Applications` 软链接 + `安装说明.txt`，`hdiutil` UDZO 压缩。

用户侧：拖进「应用程序」→ 首次右键「打开」过 Gatekeeper（没做 Apple 公证），
然后第一次出片时系统会问「允许控制 Adobe Photoshop」，选好即可。
装不上的极端情况：`xattr -dr com.apple.quarantine "/Applications/延时出片.app"`。

打包产物里的命令行仍然可用（方便排障）：

```bash
"/Applications/延时出片.app/Contents/MacOS/tlflow" --cli doctor
"/Applications/延时出片.app/Contents/MacOS/tlflow" --cli render --work <工作区>
```

实测：打包后的二进制 `--cli doctor` 全绿（PS 27.2.0 / ffmpeg 8.1.1），
并能在打包环境里跑通 `prepare` + `render`（1 帧，5824 长边）真出图；
从挂载的 dmg 直接双击启动也正常。

## 9. 环境变量速查

| 变量 | 作用 |
|---|---|
| `TLFLOW_PS_APP` | 指定要驱动的 Photoshop，如 `"Adobe Photoshop 2026"` |
| `TLFLOW_WORK_ROOT` | 工作区根目录，默认 `~/Movies/tlflow_work` |
| `TLFLOW_LINK_MODE` | `hardlink`（默认）/ `copy` / `symlink` |
| `FFMPEG` | 指定 ffmpeg 全路径，默认 `/opt/homebrew/bin/ffmpeg` |
