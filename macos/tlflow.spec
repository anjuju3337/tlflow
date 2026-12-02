# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：把 tlflow 打成 macOS .app（双击就用的窗口版）。

构建：bash macos/build_dmg.sh
产物：dist/延时出片.app、dist/tlflow-<版本>-macos.dmg
"""
import os

ROOT = os.path.dirname(SPECPATH)          # 仓库根目录
SRC = os.path.join(ROOT, "src")
ICON = os.path.join(SPECPATH, "tlflow.icns")

a = Analysis(
    [os.path.join(ROOT, "launcher.py")],
    pathex=[SRC],
    binaries=[],
    datas=[],
    hiddenimports=[
        "tlflow.cli", "tlflow.app", "tlflow.onboard", "tlflow.profiles",
        "tlflow.grade", "tlflow.grade_web", "tlflow.filter_web", "tlflow.music",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # 这些要么用不上，要么会把体积撑大几倍
    excludes=["matplotlib", "pandas", "scipy", "pytest", "setuptools", "pip",
              "PyInstaller", "IPython", "notebook"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="tlflow",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,            # 窗口程序，不带终端窗口
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,         # 跟构建机一致（本机 arm64）
    codesign_identity=None,   # 构建脚本里统一 adhoc 签名
    entitlements_file=os.path.join(SPECPATH, "entitlements.plist"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="tlflow",
)

app = BUNDLE(
    coll,
    name="延时出片.app",
    icon=ICON if os.path.isfile(ICON) else None,
    bundle_identifier="com.tlflow.macos",
    version="0.1.0",
    info_plist={
        "CFBundleName": "tlflow",
        "CFBundleDisplayName": "延时出片",
        "CFBundleShortVersionString": "0.1.0",
        "CFBundleVersion": "0.1.0",
        "LSMinimumSystemVersion": "11.0",
        # 需要在访达里双击选文件夹、驱动 Photoshop，别进沙盒
        "NSHighResolutionCapable": True,
        "LSApplicationCategoryType": "public.app-category.photography",
        "NSHumanReadableCopyright": "MIT License · github.com/anjuju3337/tlflow",
        "NSAppleEventsUsageDescription":
            "需要控制 Adobe Photoshop 打开 RAW、执行渲染脚本。",
        "NSDesktopFolderUsageDescription": "需要读取你选择的照片文件夹。",
        "NSDocumentsFolderUsageDescription": "需要读取你选择的照片文件夹。",
        "NSRemovableVolumesUsageDescription": "相机存储卡上的照片素材。",
    },
)
