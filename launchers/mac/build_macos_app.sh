#!/bin/bash
# Builds a native macOS `Shadowbox Studio.app` bundle in dist/ (or /Applications if --install)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
APP_DIR="$REPO_ROOT/dist/Shadowbox Studio.app"
if [ "${1:-}" = "--install" ]; then
  APP_DIR="/Applications/Shadowbox Studio.app"
fi

rm -rf "$APP_DIR"
mkdir -p "$APP_DIR/Contents/MacOS" "$APP_DIR/Contents/Resources"

cat > "$APP_DIR/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Shadowbox Studio</string>
  <key>CFBundleDisplayName</key><string>Shadowbox Studio</string>
  <key>CFBundleIdentifier</key><string>ai.shadowbox.studio</string>
  <key>CFBundleVersion</key><string>1.0.0</string>
  <key>CFBundleShortVersionString</key><string>1.0.0</string>
  <key>CFBundleExecutable</key><string>ShadowboxStudio</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
EOF

cat > "$APP_DIR/Contents/MacOS/ShadowboxStudio" <<EOF
#!/bin/bash
exec "$REPO_ROOT/launchers/mac/Shadowbox.command"
EOF
chmod +x "$APP_DIR/Contents/MacOS/ShadowboxStudio" "$REPO_ROOT/launchers/mac/Shadowbox.command"

echo "Built macOS App Bundle: $APP_DIR"
