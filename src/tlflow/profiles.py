#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
profiles.py — 相机配置文件（滤镜）清单。

不做预览渲染：直接把候选列出来，速度快、和 Camera Raw 里的列表一致。
默认推荐 Adobe 风景，不知道选什么就用它。
"""
import os
import sys
import subprocess

DEFAULT_PROFILE = "Adobe Landscape"
DEFAULT_LABEL = "Adobe 风景"

ADOBE = [
    ("Adobe 标准", "Adobe Color", ""),
    ("Adobe 风景", "Adobe Landscape", "推荐"),
    ("Adobe 鲜艳", "Adobe Vivid", ""),
    ("Adobe 人像", "Adobe Portrait", ""),
    ("Adobe 黑白", "Adobe Monochrome", ""),
]

BRANDS = {
    "FUJIFILM": [
        ("PROVIA 标准", "Camera PROVIA/Standard"),
        ("Velvia 鲜艳", "Camera Velvia/Vivid"),
        ("ASTIA 柔和", "Camera ASTIA/Soft"),
        ("Classic Chrome", "Camera CLASSIC CHROME"),
        ("Classic Neg", "Camera Classic Neg"),
        ("Nostalgic Neg", "Camera NOSTALGIC Neg"),
        ("ACROS 黑白", "Camera ACROS"),
        ("PRO Neg Std", "Camera PRO Neg. Std"),
        ("ETERNA 电影", "Camera ETERNA/Cinema"),
    ],
    "Canon": [
        ("标准", "Camera Standard"), ("人像", "Camera Portrait"),
        ("风光", "Camera Landscape"), ("中性", "Camera Neutral"),
        ("忠实", "Camera Faithful"), ("精致细节", "Camera Fine Detail"),
    ],
    "NIKON": [
        ("标准", "Camera Standard"), ("鲜艳", "Camera Vivid"),
        ("人像", "Camera Portrait"), ("风光", "Camera Landscape"),
        ("平面", "Camera Flat"), ("单色", "Camera Monochrome"),
    ],
    "SONY": [
        ("标准", "Camera Standard"), ("鲜艳", "Camera Vivid"),
        ("人像", "Camera Portrait"), ("风光", "Camera Landscape"),
        ("中性", "Camera Neutral"), ("FL 胶片", "Camera FL"),
        ("IN 即时", "Camera IN"), ("VV2 鲜艳", "Camera VV2"),
    ],
    "Panasonic": [
        ("标准", "Camera Standard"), ("鲜艳", "Camera Vivid"),
        ("自然", "Camera Natural"), ("风光", "Camera Landscape"),
        ("人像", "Camera Portrait"), ("单色", "Camera Monochrome"),
        ("平直", "Camera Flat"),
    ],
    "OLYMPUS": [
        ("自然", "Camera Natural"), ("鲜艳", "Camera Vivid"),
        ("柔和", "Camera Muted"), ("人像", "Camera Portrait"),
        ("i-Enhance", "Camera i-Enhance"),
    ],
    "OM Digital Solutions": [
        ("自然", "Camera Natural"), ("鲜艳", "Camera Vivid"),
        ("柔和", "Camera Muted"),
    ],
    "PENTAX": [
        ("自然", "Camera Natural"), ("鲜明", "Camera Bright"),
        ("人像", "Camera Portrait"), ("风景", "Camera Landscape"),
    ],
    "Leica": [
        ("标准", "Camera Standard"), ("鲜艳", "Camera Vivid"),
        ("自然", "Camera Natural"), ("单色", "Camera Monochrome"),
    ],
}


def _exiftool():
    """找 exiftool：macOS 先看 brew 的位置，Windows 看 LRTimelapse，最后退回 PATH。

    双击启动的 App 拿到的 PATH 只有 /usr/bin:/bin:/usr/sbin:/sbin，
    shutil.which 找不到 /opt/homebrew/bin，所以常见安装位置要显式列出来。
    """
    import shutil
    cands = [
        "/opt/homebrew/bin/exiftool",                        # brew（Apple Silicon）
        "/usr/local/bin/exiftool",                           # brew（Intel）/ 手工安装
        "/opt/local/bin/exiftool",                           # MacPorts
        os.path.join(os.path.expanduser("~"), ".local", "bin", "exiftool"),
    ]
    if sys.platform.startswith("win"):
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        cands += [os.path.join(pf, "LRTimelapse 7", "exiftool.exe"),
                  os.path.join(pf, "LRTimelapse 6", "exiftool.exe")]
    for c in cands:
        if os.path.isfile(c):
            return c
    return shutil.which("exiftool")


def detect_camera(raw_path):
    """返回 (make, model)；识别不到返回 ("", "")。"""
    et = _exiftool()
    if not et:
        return "", ""
    try:
        r = subprocess.run([et, "-s3", "-Make", "-Model", raw_path],
                           capture_output=True, text=True, timeout=30)
        lines = [x.strip() for x in (r.stdout or "").splitlines() if x.strip()]
        if len(lines) >= 2:
            return lines[0], lines[1]
    except Exception:
        pass
    return "", ""


def brand_of(make, model=""):
    up = (make or "").strip().upper()
    mu = (model or "").strip().upper()
    if not up and not mu:
        return ""            # 注意："" in "FUJIFILM" 恒为 True，空值必须先挡掉
    for k in BRANDS:
        if up and (k.upper() in up or up in k.upper()):
            return k
    for k in BRANDS:
        if mu and k.upper()[:4] in mu:
            return k
    return ""


def groups_for(make, model=""):
    """返回 [(组名, [(标签, profile, 说明)])]。"""
    brand = brand_of(make, model)
    out = [("Adobe 通用", list(ADOBE))]
    if brand:
        out.append(("%s 相机风格" % brand.title(),
                    [(lab, prof, "") for lab, prof in BRANDS[brand]]))
    return out, brand
# 拍摄时用的胶片模拟（EXIF FilmMode）→ ACR 配置文件
FILM_MAP = [
    ("velvia", "Camera Velvia/Vivid", "Velvia 鲜艳"),
    ("provia", "Camera PROVIA/Standard", "PROVIA 标准"),
    ("astia", "Camera ASTIA/Soft", "ASTIA 柔和"),
    ("classic chrome", "Camera CLASSIC CHROME", "Classic Chrome"),
    ("classic neg", "Camera Classic Neg", "Classic Neg"),
    ("nostalgic", "Camera NOSTALGIC Neg", "Nostalgic Neg"),
    ("acros", "Camera ACROS", "ACROS 黑白"),
    ("eterna", "Camera ETERNA/Cinema", "ETERNA 电影"),
    ("pro neg. std", "Camera PRO Neg. Std", "PRO Neg Std"),
    ("pro neg. hi", "Camera PRO Neg. Hi", "PRO Neg Hi"),
    ("monochrome", "Camera ACROS", "ACROS 黑白"),
    ("f-log", "Adobe Color", "Adobe 标准"),
]


def detect_film_mode(raw_path):
    """读 EXIF 里拍摄时用的胶片模拟，映射成 ACR 配置文件。返回 (label, profile) 或 None。"""
    et = _exiftool()
    if not et:
        return None
    try:
        r = subprocess.run([et, "-s3", "-FilmMode", raw_path],
                           capture_output=True, text=True, timeout=30)
        v = (r.stdout or "").strip().lower()
    except Exception:
        return None
    if not v:
        return None
    for key, prof, lab in FILM_MAP:
        if key in v:
            return lab, prof
    return None


