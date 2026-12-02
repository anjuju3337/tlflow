#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
onboard.py — 面向新手的入口：环境自检（doctor）与一键流程（start）。

设计目标：用户不需要知道"路径"是什么，也不需要记命令。
"""
import os
import sys
import time
import glob
import argparse

from .cli import RAW_EXTS


def log(msg=""):
    print(msg)
    sys.stdout.flush()


def scan_folder(path):
    """返回 (raw 文件列表, 其它图片列表, 其它文件数)"""
    raws, others = [], []
    try:
        names = os.listdir(path)
    except OSError as e:
        raise SystemExit("无法读取这个文件夹：%s" % e)
    for n in names:
        p = os.path.join(path, n)
        if not os.path.isfile(p):
            continue
        ext = n.rsplit(".", 1)[-1].lower() if "." in n else ""
        if ext in RAW_EXTS:
            raws.append(p)
        elif ext in {"jpg", "jpeg", "png", "tif", "tiff", "heic", "webp"}:
            others.append(p)
    return sorted(raws), sorted(others)


def explain_no_raw(path, others):
    log("")
    log("这个文件夹里没有找到 RAW 文件。")
    if others:
        exts = {}
        for f in others:
            e = f.rsplit(".", 1)[-1].upper()
            exts[e] = exts.get(e, 0) + 1
        detail = "、".join("%d 个 .%s" % (c, e) for e, c in sorted(exts.items(), key=lambda x: -x[1]))
        log("  检测到 %s（已被相机渲染过，再调色会失真）" % detail)
    log("  请选择相机导出的原始文件：.RAF .NEF .CR3 .ARW .ORF .RW2 .DNG …")
    log("  路径：%s" % path)


def _last_dir_file():
    base = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
    if not base:
        # macOS 上不存在 APPDATA，放到 Application Support 而不是当前目录
        base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    d = os.path.join(base, "tlflow")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "last_dir.txt")


def dur_text(n, fps):
    """把"多少张 ÷ 多少帧"说成人话。"""
    try:
        n, fps = int(n), int(fps)
    except Exception:
        return ""
    if n <= 0 or fps <= 0:
        return "还没有照片数量信息"
    sec = n / float(fps)
    m = int(sec // 60)
    if m:
        return "%d 张 ÷ %d 帧/秒  ≈  %d 分 %.1f 秒" % (n, fps, m, sec - m * 60)
    return "%d 张 ÷ %d 帧/秒  ≈  %.1f 秒" % (n, fps, sec)


def confirm_folder_gui(last, n_frames=0, fps=25):
    """选文件夹 + 选帧率。返回 (choice, fps)；choice 为 "use" / "pick" / None。"""
    if os.environ.get("TLFLOW_NO_GUI"):
        return "use", fps
    try:
        import tkinter as tk
    except Exception:
        return "use", fps
    try:
        root = tk.Tk()
    except Exception:
        return "use", fps
    root.title("延时出片")
    root.geometry("560x330")
    root.resizable(False, False)
    root.attributes("-topmost", True)
    result = {"choice": None, "fps": fps}
    FR = [12, 15, 20, 24, 25, 30]
    var = tk.StringVar(value=str(fps))

    tk.Label(root, text="照片文件夹", fg="#666",
             font=("Microsoft YaHei", 10)).pack(pady=(16, 4))
    tk.Label(root, text=last, font=("Microsoft YaHei", 11, "bold"),
             wraplength=500, justify="center").pack()

    fr = tk.Frame(root)
    fr.pack(pady=(14, 2))
    tk.Label(fr, text="每秒帧数", fg="#666",
             font=("Microsoft YaHei", 10)).pack(side="left", padx=(0, 10))
    dur = tk.Label(root, text="", fg="#b06a00", font=("Microsoft YaHei", 11, "bold"))
    dur.pack(pady=(2, 0))

    def refresh(*_a):
        try:
            f = int(var.get())
            n = int(n_frames or 0)
        except Exception:
            return
        if n <= 0:
            dur.config(text="还没有照片数量信息")
            return
        sec = n / float(f)
        m, ss = int(sec // 60), sec - int(sec // 60) * 60
        dur.config(text="%d 张 ÷ %d 帧/秒  ≈  %s" % (
            n, f, ("%d 分 %.1f 秒" % (m, ss)) if m else ("%.1f 秒" % sec)))

    for v in FR:
        tk.Radiobutton(fr, text=str(v), value=str(v), variable=var,
                       font=("Microsoft YaHei", 10), indicatoron=0, width=4,
                       selectcolor="#ffd79a", command=refresh).pack(side="left", padx=2)

    bar = tk.Frame(root)
    bar.pack(pady=(18, 0))

    def use():
        result["choice"] = "use"
        result["fps"] = int(var.get())
        root.destroy()

    def pick():
        result["choice"] = "pick"
        result["fps"] = int(var.get())
        root.destroy()

    tk.Button(bar, text="就用它", width=14, height=2, bg="#ffb454",
              font=("Microsoft YaHei", 10, "bold"), command=use).pack(side="left", padx=10)
    tk.Button(bar, text="换个文件夹…", width=14, height=2,
              font=("Microsoft YaHei", 10), command=pick).pack(side="left", padx=10)
    root.bind("<Return>", lambda e: use())
    root.bind("<Escape>", lambda e: root.destroy)
    root.protocol("WM_DELETE_WINDOW", root.destroy)
    refresh()
    root.mainloop()
    return result["choice"], result["fps"]


def ask_folder(title="选择照片文件夹"):
    """弹出系统文件夹选择框；记住上次选的位置。"""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception:
        return None
    init = None
    try:
        p0 = open(_last_dir_file(), encoding="utf-8").read().strip()
        if p0 and os.path.isdir(p0):
            init = p0
    except Exception:
        pass
    if not init:
        init = os.path.join(os.path.expanduser("~"), "Pictures")
        if not os.path.isdir(init):
            init = os.path.expanduser("~")
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    p = filedialog.askdirectory(title=title, mustexist=True, initialdir=init)
    root.destroy()
    if p:
        try:
            with open(_last_dir_file(), "w", encoding="utf-8") as f:
                f.write(os.path.abspath(p))
        except Exception:
            pass
    return p or None


def _acr_open_argv(raw_path):
    """打开 RAW（会弹出 Camera Raw）的命令行。"""
    from .cli import IS_MAC, photoshop_app, _applescript_str
    if IS_MAC:
        # macOS：让 Photoshop 自己 open，RAW 会进入 Camera Raw 界面
        return ["osascript", "-e", 'tell application "%s" to open POSIX file "%s"'
                % (_applescript_str(photoshop_app()), _applescript_str(raw_path))]
    ps1 = os.path.join(os.environ.get("TEMP", "."), "tlflow_open_acr.ps1")
    with open(ps1, "w", encoding="utf-8-sig") as f:
        f.write(_acr_ps1(raw_path))
    return ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1]


def _close_front_document():
    """调完色后把 Photoshop 里那个文档关掉（不保存）。失败就算了。"""
    from .cli import IS_MAC, photoshop_app, _applescript_str, _osascript
    if not IS_MAC:
        return
    try:
        _osascript('tell application "%s" to close front document saving no'
                   % _applescript_str(photoshop_app()), timeout=60)
    except Exception:
        pass


def _acr_ps1(raw_path, close_doc=True):
    """生成一段 PowerShell：用 Photoshop COM 打开 RAW（会弹出 Camera Raw）。"""
    p = raw_path.replace("'", "''")
    close = ""
    if close_doc:
        close = ("try { if ($app.Documents.Count -gt 0) { "
                 "$app.ActiveDocument.Close(2) } } catch {}; ")
    return (
        "$ErrorActionPreference='Stop';"
        "$app = New-Object -ComObject Photoshop.Application;"
        "try { $app.Open('%s') } catch { };"
        "%s"
        "$app = $null" % (p, close)
    )


def _wait_for_grading(raw_path, src, timeout=1800):
    """打开 ACR 让用户调色，轮询等待同名 .xmp 出现。"""
    import subprocess
    stem = os.path.splitext(raw_path)[0]
    targets = [stem + ".xmp", stem + ".XMP"]
    t0 = time.time()

    log("")
    log("第一步：调色")
    log("  正在用 Camera Raw 打开首帧，请稍等 ...")
    if os.environ.get("TLFLOW_FAKE_ACR"):
        log("  （测试模式：3 秒后模拟完成调色）")
        def fake():
            time.sleep(3)
            with open(targets[0], "w", encoding="utf-8") as f:
                f.write(open(os.environ["TLFLOW_FAKE_ACR_SRC"], encoding="utf-8").read())
        import threading
        threading.Thread(target=fake, daemon=True).start()
        proc = None
    else:
        argv = _acr_open_argv(raw_path)
        proc = subprocess.Popen(argv,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    log("  在 Camera Raw 里调到满意，点「完成」——这里会自动继续，不用按键。")
    last = 0
    while time.time() - t0 < timeout:
        for t in targets:
            if os.path.isfile(t) and os.path.getsize(t) > 100:
                time.sleep(0.6)                       # 等 ACR 写完
                log("")
                log("  已拿到调色参数：%s（用时 %.0f 秒）" % (os.path.basename(t), time.time() - t0))
                if proc is not None:
                    try:
                        proc.wait(timeout=5)
                    except Exception:
                        proc.terminate()
                _close_front_document()
                return t
        waited = int(time.time() - t0)
        if waited // 30 > last:
            last = waited // 30
            log("  仍在等待调色 ...（%d 秒）" % waited)
        time.sleep(1)

    if proc is not None:
        try:
            proc.terminate()
        except Exception:
            pass
    return None


def find_sidecar(src, raws):
    """找第一帧旁边的 .xmp（同名）"""
    if not raws:
        return None
    stem = os.path.splitext(raws[0])[0]
    for ext in (".xmp", ".XMP"):
        p = stem + ext
        if os.path.isfile(p):
            return p
    return None


# ---------------------------------------------------------------- doctor

def cmd_doctor(args):
    import importlib.util
    ok = True
    log("=" * 56)
    log(" 环境自检")
    log("=" * 56)

    def item(name, good, detail="", fix=""):
        nonlocal ok
        mark = "✓" if good else "✗"
        log("  %s  %-16s %s" % (mark, name, detail))
        if not good:
            ok = False
            if fix:
                log("     → %s" % fix)

    # Python
    item("Python", sys.version_info >= (3, 8), "%d.%d.%d" % sys.version_info[:3],
         "安装 Python 3.8 或更新版本，安装时勾选 Add to PATH")

    # 依赖
    for mod, pkg in (("numpy", "numpy"), ("PIL", "Pillow")):
        item(mod, importlib.util.find_spec(mod) is not None, "",
             "运行：pip install %s" % pkg)

    # ffmpeg
    ff = None
    try:
        from . import cli
        ff = cli.find_ffmpeg()
    except Exception:
        pass
    item("ffmpeg", bool(ff), ff or "未找到",
         ("brew install ffmpeg（默认用 /opt/homebrew/bin/ffmpeg）"
          if __import__("sys").platform == "darwin" else
          "把 ffmpeg.exe 放到工具目录，或设置环境变量 FFMPEG=完整路径"))

    # exiftool（只影响相机型号识别与"拍摄时的胶片模拟"自动选中）
    et = None
    try:
        from . import profiles as P
        et = P._exiftool()
    except Exception:
        pass
    item("exiftool", bool(et), et or "未找到（可选）",
         "brew install exiftool；没有也能跑，只是滤镜列表里不会有相机专属风格，"
         "也不会自动选中拍摄时用的胶片模拟")

    # Photoshop
    ps = None
    try:
        from . import cli
        ps = cli.find_photoshop()
    except Exception:
        pass
    item("Photoshop", bool(ps), ("版本 %s" % ps) if ps else "无法连接",
         "需要安装并能正常启动的 Photoshop（提供 Camera Raw）；"
         "装了多个版本时可用 TLFLOW_PS_APP=\"Adobe Photoshop 2026\" 指定")

    # 写权限（工作区会建在素材盘）
    import tempfile as _tf
    probe = os.environ.get("TEMP") or _tf.gettempdir()
    try:
        tmp = os.path.join(probe, "_tlflow_probe")
        with open(tmp, "w") as f:
            f.write("x")
        os.remove(tmp)
        item("临时目录写入", True, probe)
    except Exception as e:
        item("临时目录写入", False, str(e), "检查杀毒软件或权限设置")

    log("")
    if ok:
        log("全部通过。可以直接： tlflow start")
    else:
        log("有项目未通过，按上面的提示处理后重新运行 tlflow doctor")
    return 0 if ok else 1


# ---------------------------------------------------------------- start

def cmd_start(args):
    """一键流程：选文件夹 → 找 RAW → 确认 xmp → 调色 → 渲染 → 成片"""
    from . import cli

    log("=" * 56)
    log(" 延时出片 · 一键流程")
    log("=" * 56)

    src = args.src or getattr(args, "path", "") or ""
    fps = int(getattr(args, "fps", 0) or 25)
    if not src and not getattr(args, "pick", False):
        # 没给路径时，优先复用上次成功用过的文件夹
        try:
            last = open(_last_dir_file(), encoding="utf-8").read().strip()
        except Exception:
            last = ""
        if last and os.path.isdir(last) and scan_folder(last)[0]:
            choice, fps = confirm_folder_gui(last, len(scan_folder(last)[0]))
            if choice == "pick":
                src = ask_folder() or ""
                if not src:
                    raise SystemExit("已取消")
                choice2, fps = confirm_folder_gui(src, len(scan_folder(src)[0]), fps)
                if choice2 is None:
                    raise SystemExit("已取消")
            elif choice == "use":
                src = last
            else:
                raise SystemExit("已取消")
    if not src:
        log("")
        log("请选择照片文件夹（会自动弹出窗口）...")
        src = ask_folder()
        if not src:
            raise SystemExit("没有选择文件夹，已退出")
        _c, fps = confirm_folder_gui(src, len(scan_folder(src)[0]), fps)
        if _c is None:
            raise SystemExit("已取消")
    src = os.path.abspath(src).rstrip("\\/")

    raws, others = scan_folder(src)
    if not raws:
        explain_no_raw(src, others)
        raise SystemExit(1)
    try:
        with open(_last_dir_file(), "w", encoding="utf-8") as f:
            f.write(src)
    except Exception:
        pass
    log("")
    log("素材目录  %s" % src)
    log("RAW 文件  %d 个（首帧 %s）" % (len(raws), os.path.basename(raws[0])))
    if others:
        log("其它图片  %d 个（会被忽略）" % len(others))

# 已有 .xmp 就作为基底，否则用中性参数（工具自己渲染，不打扰用户）
    look = args.look or find_sidecar(src, raws)
    if look:
        log("基底调色   %s" % os.path.basename(look))
    else:
        log("基底调色   （无预设，用中性参数，稍后在向导里调）")

    work = args.work or cli.default_work(src)
    log("工作区     %s" % work)
    log("")

    # ① 只给首帧写配置（渲染留到选完滤镜）
    base_ns = argparse.Namespace(src=src, look=look or "", work=work, ev="0:0",
                                 ev_start_frame=0, ev_end_frame=0, limit=1,
                                 long=args.long, aspect=args.aspect, width=args.width,
                                 grade="", profile="")
    log("① 读取相机信息 ...")
    cli.cmd_prepare(base_ns)

    # ② 选滤镜：每个候选真渲一张，用画面说话
    from . import profiles as P
    from . import filter_web
    make, model = P.detect_camera(raws[0])
    cam = ("%s %s" % (make, model)).strip()
    profile = ""
    if not args.no_filter:
        groups, brand = P.groups_for(make, model)
        log("   相机：%s%s" % (cam or "未识别", ("（%s）" % brand) if brand else ""))
        film = P.detect_film_mode(raws[0])
        if film:
            log("   拍摄时用的滤镜：%s（已设为默认）" % film[0])
            sel_prof, sel_lab, reason = film[1], film[0], "拍摄时相机用的是这个"
        else:
            sel_prof, sel_lab, reason = P.DEFAULT_PROFILE, P.DEFAULT_LABEL, ""
        log("")
        log("② 选择滤镜 ...")
        picked = filter_web.run(groups, camera=cam,
                                selected=sel_prof, selected_label=sel_lab,
                                selected_reason=reason)
        if picked:
            profile = picked
            log("   已选：%s" % profile)
    log("")

    # ③ 用选中的滤镜写参数并渲一张样片
    log("③ 生成样片 ...")
    ns3 = argparse.Namespace(src=src, look=look or "", work=work, ev="0:0",
                             ev_start_frame=0, ev_end_frame=0, limit=1,
                             long=args.long, aspect=args.aspect, width=args.width,
                             grade="", profile=profile)
    cli.cmd_prepare(ns3)
    cli.cmd_render(argparse.Namespace(work=work, limit=1))

    # ④ 调色向导
    if args.no_tune:
        grade = ""
    else:
        log("")
        log("④ 调色向导（浏览器）...")
        cli.cmd_tune(argparse.Namespace(work=work, console=args.console))
        grade = os.path.join(work, "grade.json")

    log("")
    log("⑤ 写入全部帧的调色参数 ...")
    full_ns = argparse.Namespace(src=src, look=look or "", work=work, ev=args.ev,
                                 ev_start_frame=args.ev_start_frame, ev_end_frame=0,
                                 limit=args.limit, long=args.long, aspect=args.aspect,
                                 width=args.width, grade=grade, profile=profile)
    cli.cmd_prepare(full_ns)

    log("")
    log("⑥ 渲染全部帧（可以离开，别开 Photoshop）...")
    cli.cmd_render(argparse.Namespace(work=work, limit=args.limit))

    log("")
    log("⑦ 合成 ...")
    # 成片放在素材文件夹里的「延时出片」子目录，方便找
    if args.out:
        out_file = args.out
    else:
        out_dir = os.path.join(src, "延时出片")
        os.makedirs(out_dir, exist_ok=True)
        out_file = os.path.join(out_dir, "成片_%s.mp4" % time.strftime("%Y%m%d_%H%M"))
    asm = argparse.Namespace(work=work, width=args.width, aspect=args.aspect, crf=args.crf,
                             deflicker=args.deflicker, fade=args.fade, out=out_file,
                             fps=fps, music=args.music, music_vol=0.0,
                             music_style=args.music_style)
    cli.cmd_assemble(asm)
    # 报告也复制一份过去
    try:
        rep = os.path.join(work, "report.txt")
        if os.path.isfile(rep) and os.path.isfile(out_file):
            import shutil as _sh
            _sh.copy2(rep, os.path.join(os.path.dirname(out_file),
                                        os.path.splitext(os.path.basename(out_file))[0] + "_报告.txt"))
    except Exception:
        pass
    log("")
    log("成片目录：%s" % os.path.dirname(out_file))
    return 0









