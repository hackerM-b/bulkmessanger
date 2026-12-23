#!/usr/bin/env bash
# Build ApakaLegalBulkMessenger.app and ApakaLegalBulkMessenger.dmg on macOS.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "=== 1. Generating PNG icon ==="
python3 scripts/generate_assets.py

echo "=== 2. Building macOS .icns icon ==="
ICONSET="$ROOT/build/apaka_legal.iconset"
rm -rf "$ICONSET"
mkdir -p "$ICONSET"
SRC_PNG="$ROOT/assets/counselreach.png"

for sz in 16 32 128 256 512; do
  sips -z "$sz" "$sz" "$SRC_PNG" --out "$ICONSET/icon_${sz}x${sz}.png" >/dev/null
  dbl=$((sz * 2))
  if [ "$dbl" -le 1024 ]; then
    sips -z "$dbl" "$dbl" "$SRC_PNG" --out "$ICONSET/icon_${sz}x${sz}@2x.png" >/dev/null
  fi
done
iconutil -c icns "$ICONSET" -o "$ROOT/assets/apaka_legal.icns"

echo "=== 3. Running PyInstaller macOS bundle build ==="
pyinstaller --noconfirm --clean scripts/counselreach_mac.spec

APP_PATH="$ROOT/dist/ApakaLegalBulkMessenger.app"
if [ ! -d "$APP_PATH" ]; then
  echo "ERROR: $APP_PATH was not produced!"
  exit 1
fi

echo "=== 4. Ad-hoc signing .app bundle ==="
codesign --force --deep --sign - "$APP_PATH" || true

echo "=== 5. Packaging .dmg installer ==="
DMG_STAGING="$ROOT/build/dmg_staging"
ARCH="$(uname -m)"
DMG_OUT="$ROOT/dist/ApakaLegalBulkMessenger-macOS-${ARCH}.dmg"
rm -rf "$DMG_STAGING" "$DMG_OUT"
mkdir -p "$DMG_STAGING"
cp -R "$APP_PATH" "$DMG_STAGING/"
ln -s /Applications "$DMG_STAGING/Applications"

hdiutil create \
  -volname "Apaka Legal Bulk Messenger" \
  -srcfolder "$DMG_STAGING" \
  -ov \
  -format UDZO \
  "$DMG_OUT"

rm -rf "$DMG_STAGING"
echo "SUCCESS: Built $DMG_OUT"
ls -lh "$DMG_OUT"
