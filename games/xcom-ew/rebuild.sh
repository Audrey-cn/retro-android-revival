#!/bin/zsh
# Build to a fresh directory from the exact personal copy. Never operate on a phone here.
set -eu
umask 077
if (( $# != 2 )); then
  echo 'Usage: ./rebuild.sh /path/to/original.apk /new/output/directory' >&2
  exit 2
fi
root="${0:A:h}"
sourceApk="${1:A}"
destination="${2:A}"
u="/Applications/Unity/Hub/Editor/6000.3.26f1/PlaybackEngines/AndroidPlayer"
export JAVA_HOME="${JAVA_HOME:-$u/OpenJDK}" ANDROID_HOME="${ANDROID_HOME:-$u/SDK}"
export PATH="$JAVA_HOME/bin:$ANDROID_HOME/build-tools/36.0.0:$PATH"
[[ -r "$sourceApk" && ! -e "$destination" && -r "$ANDROID_HOME/platforms/android-36/android.jar" ]] || { echo 'Check input APK, Android SDK and unused destination.' >&2; exit 1; }
for binary in swiftc python3 javac keytool d8 dexdump zipalign apksigner aapt; do
    command -v "$binary" >/dev/null || { echo "Missing $binary" >&2; exit 1; }
done
mkdir "$destination"
python3 "$root/obb.py" "$sourceApk" --extract "$destination/obb"
main="$destination/obb/main.17.com.tt2kgames.xcomew.obb"
python3 "$root/build.py" "$sourceApk" "$destination/local.apk" "$main"
python3 "$root/verify.py" "$sourceApk" "$destination/local.apk" "$main"
