# XCOM 项目交接 · 2026-12-13（路线 A · Android 1.7.0 原版真机终版收板）

新对话以本仓库为工作目录，先看 [目录索引](INDEX.md) 与本文档。项目已确认**全面聚焦路线 A（原始 Android 1.7.0 UE3 离线版增强）**，早期 `renderlab/` PC/Web/Unity 试验原型已于 `1cbfed9` 清理归档。当前真机目标设备为 **Redmi K90 Pro Max（Android 17，Adreno 840，2608×1200）**，当前已安装并验收通过的 APK SHA-256 为 **`67308bbb377a9a16d9757f42208068b2d301d841f826db8488465c296bb4d45b`**（`verify.py PASS`）。

## 已落地并真机验收通过的全部成果

| 模块 | 实现内容 | 真机验收结果 |
| --- | --- | --- |
| **极低功耗 + 高帧率 + 静默降帧** (`enhance.py`, `xcomdebug.c`, `GameApp.java`) | ARM32 双 NOP 修复 UE3 渲染线程 `FRingBuffer` 忙等自旋；3 档帧率（`30 / 60 / 90 FPS`）；Android 11+ `Surface.setFrameRate` LTPO 屏幕刷新率对齐；回合制 4 秒无触控静默自动降帧至 30 FPS（触屏 2ms 内秒回 60/90 FPS）；音频 64 通道；`MaxAnisotropy=16`；对齐原版 Android 官方 `DynamicShadows=False` + `MobileModShadows=False` 杜绝 Adreno 840 拖动闪烁 | **K90 10s Perfetto 实测**：60 FPS 战斗实测 **`2.11 W`**（`513.7 mA @ 4.100 V`，电池 **`35.8 °C`**），基地 **`1.84 W`**，相比原版 30 FPS 基线（`9.53 W`）下降 **78%–81%** |
| **GLES2 CAS+ACES 后处理滤镜 + 全息「高级」面板** (`xcomdebug.c`, `XComUi.java`, `Advanced.java`) | GOT 挂钩 `PlatformSwapBuffers`，在片上实现 AMD FidelityFX CAS + 暗部提亮 + 电影感对比度；在原版「选项 → 高级」面板内嵌 4 行全息切角选项（游戏语言 / 帧率上限 / **画质滤镜：原版·标准电影·明亮电影** / 调试模式），普通用户无需开启调试即可即时切换滤镜 | **K90 实机截图验收通过**（4 行与底部说明零裁切） |
| **16:9 满屏零裁切 + 首次冷启动零闪退 + 息屏保活** (`GameApp.java`, `LanguageActivity.java`, `build.py`) | `onActivityCreated` 在 EGL 初始化前锁定主 GL `SurfaceView` 为 `2132×1200`（SurfaceFlinger 硬件拉伸铺满 `2608×1200` + `Window.Callback` 触摸坐标映射，零黑边零上下 UI 裁切）；彻底根治首次启动播完开篇动画后 `FES2RenderManager::UpdateAttributesAndProgram+768` 闪退；绕过 `WelcomeActivity` 旧版 OBB 体积校验；NOP 掉 `UE3JavaApp.unMakeCurrent()` (`0x6fe804`) 自杀逻辑，切桌面/锁屏秒回不重载 | **K90 首次冷启动、锁屏秒回、过场满屏全部实测通过** |
| **贴边吸附单页 3 列 `DEV` 调试面板 + 基地即刻刷新** (`DebugOverlay.java`, `XComUi.java`, `xcomdebug.c`) | 屏幕边缘 `20×46dp` 半透明原生冰青吸附小耳标（可上下拖动吸附左右边缘，过场视频与 `cin_loadscreen` 自动隐藏），**单击直接弹出单页零滚动 3 列调试面板**（基地 3×3 共 9 键，战斗 3×4 共 12 键，含一键二倍速与全队刷新行动 `UnlimitedMoves` + `resetactions`）；全部指令经 `XComGame.xxx` / `XComStrategyGame.xxx` 字节码审计；基地执行后按序自动调用 `UIStrategyHUD.ClearResources` → `UpdateDefaultResources` 及 `UpdateHeader` / `UpdateData` 实现左上角资金即刻无重影刷新 | **K90 实机截图 + 日志验收通过** |
| **全量中文汉化（界面 + 71 份报告 + 717 语音字幕）** (`localize.py`, `translations_*.py`, `translations_voice.json`, `patch_obb.py`) | Coalesced 7,104 条中文回写（含修正原版 `m_aResourceTypeNames[eResource_Money]`「制作人员 → 资金」错译）+ `patch.obb` 全部 717 个 `SN*_SF_LOC_INT.xxx` 语音包 1,319 条台词 3 字段（4,130 处）UTF-16LE 全汉化 | **K90 战斗右上角指挥官字幕与基地界面实机验证通过** |
| **无损过场 + 总空间直降 57%** (`GameApp.java`, `patch_obb.py`) | 保留原版无损 `main.17.com.tt2kgames.xcomew.obb`（`1.4 GiB`），启动自动原地打中文补丁（`<0.35s`，`main_mtime` 变更自动重打）并删除旧 1.48 GB 私有副本；`patch.obb` 仅保留 Adreno `_DXT.tfc`（`1.78 GiB → 577.2 MiB`，直省 1.21 GB）；手机总占用约 **`2.08 GB`** | **K90 实机验证通过** |

## 常用构建与验证命令

以下命令从仓库根目录执行，输出目录须尚不存在。完整构建需另行提供 `games/xcom-ew/` 下的 `offline_java.py`、`shell_ui.py`、`offline_cloud.py` 和 `Glyphs.swift`，还需要 `font.py` 指定的字体、Python `cryptography` 及 Android SDK/NDK 工具。缺少依赖时，`rebuild.sh` 在创建输出目录前退出。离线单测不需要原包、签名密钥或手机，不能替代完整构建或真机验收。

```zsh
# 1. 完整构建与校验 APK（保留 ~/.local/share/xcom-android17/offline.p12 同一签名）
./games/xcom-ew/rebuild.sh "data/source/1_cc.ccplay.com.tt2kgames.xcomew_1.7.0.apk" "data/XCOM-60fps-lowpower"

# 2. 生成瘦身汉化版 patch.obb（仅保留 _DXT.tfc + 717 个语音包中文回写）
python3 games/xcom-ew/patch_obb.py "data/XCOM-60fps-lowpower/obb/patch.17.com.tt2kgames.xcomew.obb" "data/patch.slim.zh.obb" "games/xcom-ew/translations_voice.json"

# 3. 覆盖安装到 K90（保留用户存档）与推送瘦身 patch.obb
adb install -r data/XCOM-60fps-lowpower/local.apk
adb push data/patch.slim.zh.obb /sdcard/Android/obb/com.tt2kgames.xcomew/patch.17.com.tt2kgames.xcomew.obb

# 4. 运行离线回归（需要 Python 3 和 zsh）
python3 -m unittest discover -s tests -v
```

## 本机注意事项

- 严禁删除 `data/source/` 原始安装包、`~/.local/share/xcom-android17/` 签名密钥或 K90 上 `com.tt2kgames.xcomew` 的存档；升级安装必须使用 `adb install -r`。
- 切勿在手机息屏（`mWakefulness=Dozing`）状态下执行 `adb shell am start`。
- Android 17 Scoped Storage 限制了非 root `adb shell` 直接读取 `/sdcard/Android/data/com.tt2kgames.xcomew/files/`；如需备份存档，可优先通过手机自带文件管理/系统备份或 `tools/backup_saves.sh`（在支持 `Android/data` 读取的设备上自动拉取）。
- Git 忽略的文件包含不可替代的本地数据，不要运行 `git clean -fdx`。
