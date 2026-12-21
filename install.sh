#!/bin/sh
# Sets up opz-backup: Python environment, the `opz-backup` command, and the Desktop app.
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/Desktop/OP-Z Backup.app"

ls -d /Applications/Ableton\ Live\ 11*.app >/dev/null 2>&1 || {
  echo "Ableton Live 11 was not found in /Applications."; exit 1; }

echo "Creating Python environment..."
python3 -m venv "$DIR/.venv"
"$DIR/.venv/bin/pip" -q install --disable-pip-version-check -r "$DIR/requirements.txt"

mkdir -p "$HOME/.local/bin"
ln -sf "$DIR/opz-backup" "$HOME/.local/bin/opz-backup"

echo "Building the Desktop app..."
TMP="$(mktemp -d)"
sed "s|__OPZ_DIR__|$DIR|g" "$DIR/app/main.applescript" > "$TMP/main.applescript"
rm -rf "$APP"
osacompile -o "$APP" "$TMP/main.applescript"
cp "$DIR/app/applet.icns" "$APP/Contents/Resources/applet.icns"
PB=/usr/libexec/PlistBuddy
$PB -c "Set :NSMicrophoneUsageDescription 'OP-Z Backup records the OP-Z over USB audio.'" "$APP/Contents/Info.plist" 2>/dev/null ||
  $PB -c "Add :NSMicrophoneUsageDescription string 'OP-Z Backup records the OP-Z over USB audio.'" "$APP/Contents/Info.plist"
$PB -c "Add :CFBundleIdentifier string local.opz-backup" "$APP/Contents/Info.plist" 2>/dev/null || true
/usr/bin/xattr -cr "$APP"
codesign --force --deep -s - "$APP" 2>/dev/null
touch "$APP"
rm -rf "$TMP"

echo
echo "Done."
echo "  App:     $APP"
echo "  Command: opz-backup   (make sure ~/.local/bin is on your PATH)"
