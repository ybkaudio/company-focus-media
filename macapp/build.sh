#!/bin/bash
# 기업집중탐구 편집기 빌드·설치: ~/Applications/기업집중탐구 편집기.app
# 필요: Xcode Command Line Tools (없으면 xcode-select --install)
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v swiftc >/dev/null; then
  echo "swiftc가 없어요. 먼저 실행: xcode-select --install"; exit 1
fi
NAME="기업집중탐구 편집기"
OUT="build/$NAME.app"
rm -rf build && mkdir -p "$OUT/Contents/MacOS" "$OUT/Contents/Resources"
swiftc -O -target "$(uname -m)-apple-macos12.0" CFEditor.swift -o "$OUT/Contents/MacOS/CFEditor" -framework Cocoa -framework WebKit
cp -R web "$OUT/Contents/Resources/web"
[ -f icon.icns ] && cp icon.icns "$OUT/Contents/Resources/icon.icns"
VER=$(git rev-parse --short HEAD 2>/dev/null || echo dev)
cat > "$OUT/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>$NAME</string>
  <key>CFBundleDisplayName</key><string>$NAME</string>
  <key>CFBundleIdentifier</key><string>com.companyfocus.editor</string>
  <key>CFBundleExecutable</key><string>CFEditor</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundleVersion</key><string>$VER</string>
  <key>CFBundleIconFile</key><string>icon</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSPrincipalClass</key><string>NSApplication</string>
</dict></plist>
PLIST
codesign --force --deep -s - "$OUT"
mkdir -p "$HOME/Applications"
rm -rf "$HOME/Applications/$NAME.app"
cp -R "$OUT" "$HOME/Applications/"
echo "설치됨: $HOME/Applications/$NAME.app (버전 $VER)"
open "$HOME/Applications/$NAME.app"
