# XCOM: Enemy Within (Android 1.7.0)

基于原版 Android 1.7.0（UE3 / `armeabi-v7a`）的非侵入式兼容、低功耗、画质与全量中文增强补丁，目标验收设备为 **Redmi K90 Pro Max（Android 17 / Adreno 840 / 2608×1200）**。

## 核心特性

- **极低功耗与高帧率**：ARM32 双 NOP 修复渲染线程 `FRingBuffer` 忙等自旋；内置 `30 / 60 / 90 FPS` 3 档切换；Android 11+ `Surface.setFrameRate` LTPO 屏幕刷新率对齐；回合制 4 秒无触控静默自动降帧至 30 FPS（触屏 2ms 内秒回满速）。
- **画质与全面屏适配**：GOT 挂钩 `PlatformSwapBuffers` 实现片上 GLES2 CAS+ACES 后处理滤镜（原版 / 标准电影 / 明亮电影，普通玩家可在「选项 → 高级」直接即时切换）；16:9 硬件满屏铺满（零黑边、零上下 UI 裁切）；`MaxAnisotropy=16`；保留无损原版过场动画；对齐官方 Android `DynamicShadows=False` 彻底消除 Adreno 840 拖动闪烁。
- **稳定性修复**：在 `onActivityCreated` 提前锁定 GL `SurfaceView` 彻底根治首次冷启动闪退；NOP 掉 `UE3JavaApp.unMakeCurrent()` 自杀逻辑实现锁屏/切后台秒回不重载。
- **全量汉化与瘦身 -57%**：Coalesced 7,104 条中文回写（含 71 份研究报告与「资金」词条修正）+ `patch.obb` 717 个语音包（1,319 条台词 / 4,130 处）全汉化；`main.obb` 启动原地打补丁消除 1.48 GB 私有副本，`patch.obb` 仅保留 Adreno `_DXT.tfc`（`1.78 GiB → 577 MiB`），手机总占用约 `2.08 GB`。
- **全息「高级」面板与贴边单页 `DEV` 调试**：原生切角全息 4 行设置面板；屏幕边缘半透明吸附小耳标，单击直开 3 列零滚动基地（9 键，支持左上角 HUD 即刻刷新）与战斗（12 键，含一键二倍速与全队刷新行动）调试面板。

## K90 实测数据（10 秒 Perfetto）

| 场景 | 原版基线（30 FPS） | 本版实测（60 FPS + 滤镜 + LTPO/静默降帧） | 降幅 |
| --- | --- | --- | --- |
| **3D 战斗** | `9.53 W` | **`2.11 W`**（`513.7 mA @ 4.100 V`，`35.8 °C`） | **-77.9%** |
| **基地界面** | `9.53 W` | **`1.84 W`**（`436.8 mA @ 4.205 V`，`35.1 °C`） | **-80.7%** |

## 构建与安装

详见 [HANDOFF.md](HANDOFF.md)。需自备正版原包置于仓库根目录 `data/source/`（已 `.gitignore`）。
