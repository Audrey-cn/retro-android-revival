#!/bin/zsh
# One-click backup of XCOM: Enemy Within campaign saves from connected Android device via ADB.
set -eu

ROOT="${0:A:h:h}"
SERIAL="${1:-$(adb devices | awk 'NR>1 && $2=="device" {print $1; exit}')}"
if [[ -z "$SERIAL" ]]; then
  echo "No authorized ADB device found." >&2
  exit 1
fi

STAMP="$(date +%Y%m%d-%H%M%S)"
DEST="$ROOT/local/saves-backup-$STAMP"
REMOTE_BASE="/sdcard/Android/data/com.tt2kgames.xcomew/files/XCOM-Enemy Within/XComGame"

if ! adb -s "$SERIAL" shell "[ -r \"$REMOTE_BASE/SaveData\" ] || [ -r \"$REMOTE_BASE/Save\" ]" 2>/dev/null; then
  echo "Notice: Android 14+ / 17 Scoped Storage blocks non-root adb access to:" >&2
  echo "  $REMOTE_BASE" >&2
  echo "Your saves remain safe across 'adb install -r' upgrades; use MIUI/system backup or a document-tree file manager to export them." >&2
  exit 0
fi

mkdir -p "$DEST"
echo "Backing up XCOM saves from $SERIAL -> $DEST"
for sub in SaveData Save; do
  if adb -s "$SERIAL" shell "[ -d \"$REMOTE_BASE/$sub\" ]" 2>/dev/null; then
    adb -s "$SERIAL" pull "$REMOTE_BASE/$sub" "$DEST/$sub"
  fi
done
echo "Done! Saved files:"
find "$DEST" -type f -maxdepth 3 -exec ls -lh {} +
