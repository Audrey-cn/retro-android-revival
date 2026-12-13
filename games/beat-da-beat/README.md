# Beat Da Beat (Android 17 Preservation & Debug Overlay)

- **Engine / ABI**: Unity IL2CPP (`arm64-v8a`), Target SDK 36
- **Official App Name**: `Beat Da Beat` (`1.0.0`, `versionCode=13`)
- **Features**:
  - Official naming restored (`Beat Da Beat Offline` → `Beat Da Beat`, `0.1.11` → `1.0.0`).
  - Zero-invasive `Application` shim ([BdbApp.java](BdbApp.java)) + neon synthwave edge-snap single-page 3×3 debug panel ([BdbUi.java](BdbUi.java), [BdbOverlay.java](BdbOverlay.java)).
  - Standard IL2CPP runtime reflection bridge ([bdbdebug.c](bdbdebug.c)) invoking built-in `SROptions` (`Cheat_Money`, `Cheat_Currency`, `UnlockAllShips`, `DisableAds`, `Cheat_InfiniteHealth`, `Cheat_InfiniteBomb`, `Health_ReplenishHealth`, `Cheat_GameSpeed`, `ResetGameSpeed`) with zero hardcoded offsets and zero edits to `libil2cpp.so`.

## Build

```zsh
u="/Applications/Unity/Hub/Editor/6000.3.26f1/PlaybackEngines/AndroidPlayer"
export JAVA_HOME="$u/OpenJDK" ANDROID_HOME="$u/SDK"
export PATH="$JAVA_HOME/bin:$ANDROID_HOME/build-tools/36.0.0:$PATH"
python3 games/beat-da-beat/build.py
```
