#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
grade.py — 调色参数定义与预览算子。

四步各调一个量：阴影 / 高光 / 饱和度 / 去除薄雾。
每一步给一组候选值，界面上并排显示，选一个即可。
"""
import os
import sys
import json
import argparse

import numpy as np
from PIL import Image, ImageDraw, ImageFont

Image.MAX_IMAGE_PIXELS = None
# 中文字体：Windows 用雅黑，macOS 用苹方（没装就用黑体/宋体顶一下）
FONT = (r"C:\Windows\Fonts\msyh.ttc" if sys.platform.startswith("win") else
        next((p for p in ("/System/Library/Fonts/PingFang.ttc",
                          "/System/Library/Fonts/STHeiti Medium.ttc",
                          "/System/Library/Fonts/Supplemental/Songti.ttc")
              if os.path.isfile(p)), "/System/Library/Fonts/STHeiti Medium.ttc"))

# 四步的顺序与候选值（按你的要求）
STEPS = [
    ("shadows", "阴影", [-20, -10, 0, 10, 20, 30, 40, 50, 60],
     "提亮暗部；负值压暗"),
    ("highlights", "高光", [-60, -50, -40, -30, -20, -10, 0, 10, 20],
     "压低过亮处；负得越多越暗"),
    ("saturation", "饱和度", [-10, -5, 0, 5, 10, 15, 25, 30, 35],
     "整体色彩浓淡"),
    ("dehaze", "去除薄雾", [-10, -5, 0, 5, 10, 15, 25, 30, 35],
     "去灰、增加通透感"),  # ACR 的 Dehaze 范围 0..100，负值表示加雾
]
DEFAULT = dict(shadows=0, highlights=0, saturation=0, dehaze=0)


def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except Exception:
        return ImageFont.load_default()


def luma(a):
    return a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722


def _box_blur(a, r):
    if r < 1:
        return a
    h, w = a.shape
    k = 2 * r + 1
    pad = np.pad(a, ((0, 0), (r, r)), mode="edge")
    cs = np.cumsum(pad, axis=1, dtype=np.float64)
    cs = np.concatenate([np.zeros((h, 1)), cs], axis=1)
    out = (cs[:, k:] - cs[:, :-k]) / k
    pad = np.pad(out, ((r, r), (0, 0)), mode="edge")
    cs = np.cumsum(pad, axis=0, dtype=np.float64)
    cs = np.concatenate([np.zeros((1, out.shape[1])), cs], axis=0)
    return ((cs[k:, :] - cs[:-k, :]) / k).astype(np.float32)


def apply_params(img, params, blur_scale=1.0):
    """按四步参数渲染预览。

    阴影/高光/去雾都只改**亮度**，颜色按"色度偏移"重建：
    暗部不做比例放大（否则近黑处的噪点会被乘成彩块）。
    """
    x = np.asarray(img, np.float32).copy()
    L = luma(x)
    Ln = np.clip(L, 1e-4, 1.0)
    L3 = L[..., None]

    sh = float(params.get("shadows", 0)) / 100.0
    hi = float(params.get("highlights", 0)) / 100.0

    L2 = L
    if sh:      # 暗部提升（近黑处最多 +0.25，与 ACR 量级接近）
        L2 = L2 + sh * 0.25 * (1.0 - L2) * (1.0 - L2)
    if hi:      # 负=压高光，正=提亮高光
        L2 = L2 + hi * 0.25 * (L2 * L2)
    L2 = np.clip(L2, 0.0, 1.0)

    # 亮度比 → 用暗部阻尼后的比例重建颜色
    k = L2 / Ln
    damp = Ln / (Ln + 0.15)          # 黑处≈0，中间调≈1
    k_eff = np.clip(1.0 + (k - 1.0) * damp, 0.5, 2.2)
    x = L2[..., None] + (x - L3) * k_eff[..., None]

    if hi:
        # 压高光时 ACR 反而更艳（实测 -60 时彩度 8.5→9.2），补一点饱和
        Lh = luma(x)[..., None]
        x = Lh + (x - Lh) * (1.0 - hi * 0.30)

    sat = float(params.get("saturation", 0)) / 100.0
    if sat:
        L4 = luma(x)[..., None]
        x = L4 + (x - L4) * (1.0 + sat)

    de = float(params.get("dehaze", 0)) / 100.0
    if de:
        L5 = luma(x).astype(np.float32)
        rad = max(4, int(round(16 * blur_scale)))
        det = L5 - _box_blur(L5, rad)
        # ACR 的去雾 = 整体压暗 + 局部对比增加（实测 +35 时亮度 0.409→0.371）
        L6 = np.clip(L5 * (1.0 - 0.22 * de) + de * 0.8 * det, 1e-4, 1.0)
        k2 = L6 / np.clip(L5, 1e-4, 1.0)
        damp2 = np.clip(L5, 0, 1) / (np.clip(L5, 0, 1) + 0.05)
        k2 = 1.0 + (k2 - 1.0) * damp2
        x = L6[..., None] + (x - L5[..., None]) * k2[..., None]
        # 去雾同时会提高色彩浓度（实测 +35 时彩度 8.5→9.6）
        L7 = luma(x)[..., None]
        x = L7 + (x - L7) * (1.0 + 0.37 * de)

    return np.clip(x, 0, 1)


def load_base(path, w=1500):
    im = Image.open(path).convert("RGB")
    if im.width > w:
        im = im.resize((w, int(round(im.height * w / im.width))), Image.LANCZOS)
    return np.asarray(im, np.float32) / 255.0


# ---------------------------------------------------------------- 命令行版（保留）

def read_xmp_values(path):
    import re
    t = open(path, encoding="utf-8-sig").read()

    def val(k, d):
        m = re.search(r'crs:%s="([^"]*)"' % k, t)
        try:
            return float(m.group(1)) if m else d
        except Exception:
            return d
    return dict(highlights=val("Highlights2012", 0.0), shadows=val("Shadows2012", 0.0),
                vibrance=val("Vibrance", 0.0), saturation=val("Saturation", 0.0),
                dehaze=val("Dehaze", 0.0), exposure=val("Exposure2012", 0.0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    base = load_base(args.base)
    out = args.out or os.path.join(os.path.dirname(os.path.abspath(args.base)), "grade.json")
    cur = dict(DEFAULT)
    print("四步调色：阴影 / 高光 / 饱和度 / 去除薄雾")
    for key, name, values, hint in STEPS:
        print("\n%s（%s）候选：%s" % (name, hint, " ".join("%+d" % v for v in values)))
        while True:
            s = input("  选择数值（回车=0）: ").strip()
            if s == "":
                v = 0
                break
            try:
                v = int(s)
                if v in values:
                    break
                print("  只能从上面这些值里选")
            except ValueError:
                print("  请输入数字")
        cur[key] = v

    with open(out, "w", encoding="utf-8") as fh:
        json.dump(cur, fh, indent=1, ensure_ascii=False)
    print("\n最终：" + "  ".join("%s %+d" % (n, cur[k]) for k, n, _, _ in STEPS))
    print("已写入 %s" % out)


def run(base_path, out_path, no_open=True):
    argv = sys.argv[:]
    sys.argv = ["grade.py", "--base", base_path, "--out", out_path]
    try:
        main()
    finally:
        sys.argv = argv


if __name__ == "__main__":
    main()





