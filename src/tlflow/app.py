#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
app.py — 桌面窗口版入口（打包成 exe 用）。

一个窗口完成全部：选文件夹 → 选帧率 → 开始 → 看进度 → 打开成片。
背后仍然是 tlflow 的命令行流程，输出被重定向到窗口里的日志区。
"""
import os
import sys
import json
import queue
import shutil
import threading

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext

IS_MAC = sys.platform == "darwin"

APP_TITLE = "延时出片"
FPS_CHOICES = ["12", "15", "20", "24", "25", "30"]
LOG_FONT = ("Menlo", 9) if IS_MAC else ("Consolas", 9)


def open_in_file_manager(path):
    """在访达 / 资源管理器里打开目录。"""
    if IS_MAC:
        import subprocess
        subprocess.Popen(["open", path])
    else:
        os.startfile(path)


def cfg_path():
    base = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
    if not base:
        base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    d = os.path.join(base, "tlflow")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "gui.json")


def load_cfg():
    try:
        return json.load(open(cfg_path(), encoding="utf-8"))
    except Exception:
        return {}


def save_cfg(c):
    try:
        json.dump(c, open(cfg_path(), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    except Exception:
        pass


def count_raw(folder):
    try:
        from tlflow.cli import frames_in
        return len(frames_in(folder))
    except Exception:
        try:
            exts = (".raf", ".nef", ".cr2", ".cr3", ".arw", ".orf", ".rw2", ".dng",
                    ".srw", ".pef", ".x3f", ".tif", ".tiff")
            return sum(1 for n in os.listdir(folder) if n.lower().endswith(exts))
        except Exception:
            return 0


class App:
    def __init__(self, root):
        self.root = root
        self.cfg = load_cfg()
        self.q = queue.Queue()
        self.proc = None
        self.running = False

        root.title(APP_TITLE)
        root.geometry("760x560")
        root.minsize(680, 480)

        pad = {"padx": 14, "pady": 6}

        top = ttk.Frame(root)
        top.pack(fill="x", **pad)

        ttk.Label(top, text="照片文件夹").grid(row=0, column=0, sticky="w")
        self.folder = tk.StringVar(value=self.cfg.get("folder", ""))
        ttk.Entry(top, textvariable=self.folder).grid(row=0, column=1, sticky="we", padx=8)
        ttk.Button(top, text="选择…", command=self.pick_folder, width=8).grid(row=0, column=2)
        top.columnconfigure(1, weight=1)

        row2 = ttk.Frame(root)
        row2.pack(fill="x", **pad)
        ttk.Label(row2, text="每秒帧数").pack(side="left")
        self.fps = tk.StringVar(value=self.cfg.get("fps", "25"))
        cb = ttk.Combobox(row2, textvariable=self.fps, values=FPS_CHOICES,
                          width=5, state="readonly")
        cb.pack(side="left", padx=8)
        cb.bind("<<ComboboxSelected>>", lambda e: self.refresh_dur())
        self.dur = ttk.Label(row2, text="")
        self.dur.pack(side="left", padx=10)

        ttk.Label(row2, text="长边").pack(side="left", padx=(20, 0))
        self.width = tk.StringVar(value=str(self.cfg.get("width", 3840)))
        ttk.Combobox(row2, textvariable=self.width, values=["3840", "2560", "1920", "1280"],
                     width=6, state="readonly").pack(side="left", padx=8)

        btns = ttk.Frame(root)
        btns.pack(fill="x", **pad)
        self.go = ttk.Button(btns, text="开始出片", command=self.start)
        self.go.pack(side="left")
        self.open_btn = ttk.Button(btns, text="打开成片目录", command=self.open_out, state="disabled")
        self.open_btn.pack(side="left", padx=8)
        ttk.Button(btns, text="看看效果", command=self.show_demo, width=10).pack(side="right")

        self.pb = ttk.Progressbar(root, mode="determinate", maximum=100)
        self.pb.pack(fill="x", padx=14, pady=(2, 6))

        self.log = scrolledtext.ScrolledText(root, height=20, font=LOG_FONT)
        self.log.pack(fill="both", expand=True, padx=14, pady=(0, 10))

        root.after(120, self.pump)
        self.folder.trace_add("write", lambda *a: self.refresh_dur())
        self.refresh_dur()
        self.show_env()

    # ------------------------------------------------------------ 界面动作
    def refresh_dur(self):
        f = self.folder.get().strip()
        if not f or not os.path.isdir(f):
            self.dur.config(text="")
            return
        n = count_raw(f)
        try:
            fr = int(self.fps.get())
        except Exception:
            fr = 25
        if n <= 0:
            self.dur.config(text="没有找到 RAW 文件")
            return
        sec = n / fr
        m = int(sec // 60)
        self.dur.config(text="%d 张 ÷ %d 帧/秒 ≈ %s" % (
            n, fr, ("%d 分 %.1f 秒" % (m, sec - m * 60)) if m else ("%.1f 秒" % sec)))

    def pick_folder(self):
        d = filedialog.askdirectory(title="选择照片文件夹",
                                    initialdir=self.folder.get() or os.path.expanduser("~"))
        if d:
            self.folder.set(d)
            self.cfg["folder"] = d
            save_cfg(self.cfg)

    def show_demo(self):
        import webbrowser
        webbrowser.open("https://github.com/anjuju3337/tlflow")

    def open_out(self):
        d = os.path.join(self.folder.get(), "延时出片")
        if os.path.isdir(d):
            try:
                open_in_file_manager(d)
            except Exception as e:
                messagebox.showwarning(APP_TITLE, "打不开目录：%s" % e)

    def show_env(self):
        """启动时先把环境摆出来，少踩坑（找不到 PS / ffmpeg 当场看得见）。

        这里只读看硬盘上的 App 和 PATH，不启动 Photoshop。
        """
        try:
            from tlflow import cli
            bundles = cli.photoshop_bundles() if cli.IS_MAC else []
            if cli.IS_MAC:
                if bundles:
                    name, path = bundles[0]
                    ver = cli.photoshop_version_on_disk(path)
                    self.logline("Photoshop  %s %s" % (name, ("（%s）" % ver) if ver else ""))
                else:
                    self.logline("Photoshop  ✗ 没找到（需要装了 Camera Raw 的 PS）")
            else:
                self.logline("Photoshop  COM 驱动（Windows）")
            ff = None
            try:
                ff = cli.find_ffmpeg()
            except Exception:
                pass
            self.logline("ffmpeg     %s" % (ff or "✗ 没找到"))
            try:
                from tlflow import profiles as P
                et = P._exiftool()
            except Exception:
                et = None
            self.logline("exiftool   %s" % (et or "✗ 没找到（相机型号/胶片模拟读不到；brew install exiftool）"))
            self.logline("工作区     %s" % os.path.expanduser("~/Movies/tlflow_work")
                        if cli.IS_MAC else "工作区     素材盘 _tlflow_work")
            self.logline("")
        except Exception as e:
            self.logline("环境自检失败：%s" % e)

    def logline(self, s):
        self.log.insert("end", s + "\n")
        self.log.see("end")

    # ------------------------------------------------------------ 运行
    def start(self):
        if self.running:
            return
        if not hasattr(self, "_flags"):
            self._flags = {}
        folder = self.folder.get().strip()
        if not folder or not os.path.isdir(folder):
            messagebox.showwarning(APP_TITLE, "先选一个照片文件夹")
            return
        if count_raw(folder) == 0:
            messagebox.showwarning(APP_TITLE, "这个文件夹里没有 RAW 文件")
            return
        self.cfg.update(folder=folder, fps=self.fps.get(), width=self.width.get())
        save_cfg(self.cfg)

        self.log.delete("1.0", "end")
        self.running = True
        self.go.config(state="disabled", text="处理中…")
        self.pb["value"] = 0
        self.total = 0
        threading.Thread(target=self.worker, args=(folder,), daemon=True).start()

    def worker(self, folder):
        """在窗口进程内直接跑流程，stdout 重定向到日志区（不起子进程）。"""
        import argparse
        from tlflow import onboard

        ns = argparse.Namespace(
            path=folder, src="", pick=False, look="", grade="", work="",
            ev="0:0", ev_start_frame=0, limit=0, long=0, aspect="auto",
            width=int(self.width.get()), crf=16, fps=int(self.fps.get()),
            deflicker=0.6, fade=0.4, music="auto", music_style="air", out="",
            no_tune=self._flags.get("no_tune", False),
            no_filter=self._flags.get("no_filter", False), console=False)

        q = self.q

        class Sink:
            def write(self, s):
                if s and s.strip():
                    q.put(("line", s.rstrip()))

            def flush(self):
                pass

        old = sys.stdout
        sys.stdout = Sink()
        try:
            code = onboard.cmd_start(ns) or 0
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 1
        except Exception as e:
            import traceback
            q.put(("line", "出错了：%s" % e))
            q.put(("line", traceback.format_exc()))
            code = 1
        finally:
            sys.stdout = old
            for f in (sys.stderr,):
                pass
        q.put(("done", 0 if code in (0, None) else code))

    def pump(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "line":
                    self.logline(payload)
                    self.track(payload)
                elif kind == "done":
                    self.running = False
                    self.go.config(state="normal", text="开始出片")
                    if payload == 0:
                        self.pb["value"] = 100
                        self.open_btn.config(state="normal")
                        self.logline("\n完成。成片在图片文件夹里的「延时出片」目录。")
                    else:
                        self.logline("\n出错了（返回码 %s），看上面的日志。" % payload)
        except queue.Empty:
            pass
        self.root.after(120, self.pump)

    def track(self, line):
        # 解析 "12/273 帧" 更新进度
        import re
        m = re.search(r"(\d+)/(\d+)\s*帧", line)
        if m:
            done, total = int(m.group(1)), int(m.group(2))
            if total:
                self.pb["value"] = min(100, done * 100.0 / total)


def main():
    try:
        from tlflow.cli import ensure_tool_path
        ensure_tool_path()
    except Exception:
        pass
    root = tk.Tk()
    try:
        root.tk.call("tk", "scaling", 1.15)
    except Exception:
        pass
    app = App(root)
    app._flags = {
        "no_tune": "--no-tune" in sys.argv,
        "no_filter": "--no-filter" in sys.argv,
    }
    # 把文件夹拖到 exe 上即可带入；设 TLFLOW_AUTOSTART=1 则自动开跑
    argv = [a for a in sys.argv[1:] if not a.startswith("-")]
    if argv and os.path.isdir(argv[0]):
        app.folder.set(os.path.abspath(argv[0]))
        app.refresh_dur()
        if os.environ.get("TLFLOW_AUTOSTART"):
            root.after(700, app.start)
    root.mainloop()


if __name__ == "__main__":
    main()



