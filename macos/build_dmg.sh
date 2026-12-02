#!/usr/bin/env bash
# 构建 macOS 安装包：延时出片.app + .dmg
#
#   bash macos/build_dmg.sh
#
# 构建机需要（只有构建时用得上，产物自带 Python，用户机器上不需要）：
#   brew install python@3.13 python-tk@3.13
#
# 产物：
#   dist/延时出片.app
#   dist/tlflow-<版本>-macos-<arch>.dmg
#
# 注意：所有中间产物都在 build/ 目录（$TLFLOW_BUILD_DIR 可改）。别在 iCloud /
# 网盘同步的目录里直接签——同步守护进程会往 .app 上贴 com.apple.FinderInfo，
# codesign 会报 "resource fork, Finder information, or similar detritus not allowed"。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

VERSION="${VERSION:-0.1.0}"
ARCH="$(uname -m)"
PYTHON="${PYTHON:-/opt/homebrew/opt/python@3.13/bin/python3.13}"
APP_NAME="延时出片"
WORK="${TLFLOW_BUILD_DIR:-$ROOT/build}"      # 纯本地目录，不放同步盘
VENV="$WORK/venv"
OUT="$ROOT/dist"

# 仓库本身在同步盘里时，中间产物挪到临时目录去签，免得签名被 xattr 弄脏
case "$WORK" in
  *Documents*|*Dropbox*|*OneDrive*)
    WORK="${TMPDIR:-/tmp}/tlflow-build"
    VENV="$WORK/venv"
    echo "注意：$ROOT 在同步目录里，中间产物改用 $WORK"
    ;;
esac
mkdir -p "$WORK" "$OUT"

echo "==> 检查构建用 Python（需要 tkinter / Tk 8.6+）"
if [ ! -x "$PYTHON" ]; then
  echo "找不到 $PYTHON" >&2
  echo "先装：brew install python@3.13 python-tk@3.13" >&2
  exit 1
fi
"$PYTHON" - <<'PY'
import sys, tkinter
if tkinter.TkVersion < 8.6:
    sys.exit("Tk %s 太旧，出不了窗口（macOS 上要 8.6+）：brew install python-tk@3.13"
             % tkinter.TkVersion)
print("    Python %s，Tk %s" % (sys.version.split()[0], tkinter.TkVersion))
PY

echo "==> 准备构建环境（venv 在 $VENV）"
if [ ! -x "$VENV/bin/pyinstaller" ]; then
  "$PYTHON" -m venv "$VENV"
  "$VENV/bin/pip" -q install --upgrade pip
  "$VENV/bin/pip" -q install numpy Pillow pyinstaller
fi

echo "==> 生成应用图标"
ICNS="$ROOT/macos/tlflow.icns"
if [ ! -f "$ICNS" ]; then
  SRC_IMG="$ROOT/docs/images/hero.jpg"
  ICONSET="$WORK/tlflow.iconset"
  rm -rf "$ICONSET"; mkdir -p "$ICONSET"
  # 居中裁成正方形再缩到各个尺寸（hero.jpg 是 1600x1200）
  TMP="$WORK/icon_base.png"
  sips -s format png --cropToHeightWidth 1200 1200 "$SRC_IMG" --out "$TMP" >/dev/null
  for SZ in 16 32 128 256 512; do
    sips -z $SZ $SZ             "$TMP" --out "$ICONSET/icon_${SZ}x${SZ}.png"       >/dev/null
    sips -z $((SZ*2)) $((SZ*2)) "$TMP" --out "$ICONSET/icon_${SZ}x${SZ}@2x.png"   >/dev/null
  done
  iconutil -c icns "$ICONSET" -o "$ICNS"
fi

echo "==> 跑单元测试"
"$VENV/bin/pip" -q install pytest 2>/dev/null || true
PYTHONPATH=src "$VENV/bin/python" -m pytest tests/ -q

echo "==> PyInstaller 打包"
rm -rf "$WORK/pyi" "$WORK/dist"
"$VENV/bin/pyinstaller" --noconfirm --clean \
  --distpath "$WORK/dist" --workpath "$WORK/pyi" \
  "$ROOT/macos/tlflow.spec" >"$WORK/pyinstaller.log" 2>&1 || {
    tail -30 "$WORK/pyinstaller.log" >&2
    exit 1
  }
APP="$WORK/dist/$APP_NAME.app"

echo "==> adhoc 签名"
# 同步盘/网盘守护进程可能给 .app 贴 FinderInfo，签名前先清干净
xattr -cr "$APP" 2>/dev/null || true
codesign --force --deep --sign - \
  --options runtime \
  --identifier com.tlflow.macos \
  --entitlements "$ROOT/macos/entitlements.plist" \
  "$APP"
codesign --verify --deep --strict --verbose=2 "$APP" 2>&1 | tail -2

echo "==> 组装 dmg"
STAGE="$WORK/dmg"
rm -rf "$STAGE"; mkdir -p "$STAGE"
ditto "$APP" "$STAGE/$APP_NAME.app"
ln -s /Applications "$STAGE/Applications"
cp "$ROOT/macos/安装说明.txt" "$STAGE/安装说明.txt"
xattr -cr "$STAGE" 2>/dev/null || true

DMG_BASE="tlflow-${VERSION}-macos-${ARCH}"
rm -f "$WORK/$DMG_BASE.dmg"
hdiutil create -quiet -volname "$APP_NAME" -srcfolder "$STAGE" \
  -fs HFS+ -format UDZO -ov "$WORK/$DMG_BASE.dmg"

echo "==> 复制到 dist/"
rm -rf "$OUT/$APP_NAME.app"
ditto "$APP" "$OUT/$APP_NAME.app" 2>/dev/null || cp -R "$APP" "$OUT/"
cp "$WORK/$DMG_BASE.dmg" "$OUT/$DMG_BASE.dmg"

echo
echo "完成："
echo "    $OUT/$APP_NAME.app      $(du -sh "$APP" | cut -f1)"
echo "    $OUT/$DMG_BASE.dmg      $(du -sh "$OUT/$DMG_BASE.dmg" | cut -f1)"
shasum -a 256 "$OUT/$DMG_BASE.dmg" | sed 's/^/    sha256 /'
