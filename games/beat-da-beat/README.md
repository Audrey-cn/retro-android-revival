# Beat Da Beat (Android 17)

基于 Unity IL2CPP（`arm64-v8a`，Target SDK 36）离线版的正式化命名与原生级调试面板扩展，目标验收设备为 **Redmi K90 Pro Max（Android 17）**。

## 核心特性

- **正式版本命名**：桌面应用名由 `Beat Da Beat Offline` 规范为 **`Beat Da Beat`**，版本号升级为 **`1.0.0`**（`versionCode=13`）。
- **零侵入 IL2CPP 调试桥接**（[bdbdebug.c](bdbdebug.c)）：不修改原版 `libil2cpp.so` 一字节，通过标准导出 `il2cpp_*` 运行时反射 API 直接调用游戏内置 `SROptions`，并实时回读当前 `金币 · 货币 · 速度` 与开关状态。
- **电音霓虹贴边单页 3×3 调试面板**（[BdbUi.java](BdbUi.java)、[BdbOverlay.java](BdbOverlay.java)、[BdbApp.java](BdbApp.java)）：
  - 屏幕边缘半透明吸附小耳标，支持上下拖动与左右贴边吸附持久化，**单击直接展开单页零滚动 3×3 面板**：
    - **资源与解锁**：`金币 +10000` | `货币 +5000` | `解锁全部飞船`（同步去广告）
    - **战斗爽玩**：`无敌免伤（开/关）` | `无限炸弹（开/关）` | `立即回满血`
    - **关卡与节奏**：`解锁全关卡`（`BeatAll`） | `子弹时间 0.7×` | `关闭全部作弊`

## K90 实测数据（10 秒 Perfetto）

- **整机平均功耗**：**`2.29 W`**（`567.6 mA @ 4.042 V`，电池温度 **`36.0 °C`**）
- **实机反射调用**：`set_Cheat_Money` / `set_Cheat_Currency` / `UnlockAllShips` / `DisableAds` / `BeatAll` / `set_Cheat_InfiniteHealth` 全部返回 `exc=0x0`。

## 构建与安装

```zsh
u="/Applications/Unity/Hub/Editor/6000.3.26f1/PlaybackEngines/AndroidPlayer"
export JAVA_HOME="$u/OpenJDK" ANDROID_HOME="$u/SDK"
export PATH="$JAVA_HOME/bin:$ANDROID_HOME/build-tools/36.0.0:$PATH"

# 需先将原始 APK 放入仓库根目录 data/source/beat-da-beat/（已 .gitignore）
python3 games/beat-da-beat/build.py
adb install -r releases/Beat-Da-Beat-1.0.0.apk
```
