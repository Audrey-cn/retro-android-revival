# Android 17 Legacy Game Revival — Field Playbook

从 Redmi K90 Pro Max（Android 17 / Snapdragon 8 Elite / Adreno 840 / 2608×1200 LTPO）实机改造多款老手游沉淀出的 **10 条反直觉实战避坑铁律**：

1. **二进制 `AndroidManifest.xml` 属性必须按 `resourceId` 严格升序排列**
   - Android `PackageParser` 查找属性使用二分查找。注入 `android:name` (`0x01010003`) 时，如果插在 `android:label` (`0x01010001`) 或 `android:icon` (`0x01010002`) 之前，系统将直接读不到应用名和图标（退回包名 + 默认小绿机器人）。使用 [apk_patch.py](apk_patch.py) 自动按 `resourceId` 升序插入。
2. **`resources.arsc` 原地改名必须保持未压缩且 4-byte 对齐**
   - Android 11+ / Target SDK 36 强制要求 `resources.arsc` 与 `.so` 在 APK 内保持未压缩（`compress_type=0`）并经 `zipalign -p 4` 对齐；UTF-8 字符串池原地缩短替换只需更新前 2 字节长度前缀并 NUL 填充，不移动任何 chunk 偏移。
3. **绝对不要在设备息屏（`mWakefulness=Dozing`）时 `adb shell am start`**
   - 息屏拉起 3D 游戏会在 EGL 首帧初始化前被系统挂起，后续解锁必现原生渲染线程空指针崩溃。自动化脚本拉起前必检 `dumpsys power | grep mWakefulness=Awake`。
4. **超宽屏 16:9 锁定 `SurfaceView.setFixedSize()` 必须在 `onActivityCreated`（EGL 初始化之前）完成**
   - 若等到 `onGlobalLayout` 或播完开篇动画后才首次调用 `setFixedSize()`，会在渲染线程刚画第一帧时触发 `surfaceChanged` 重建 EGL Surface，直接导致首次冷启动 `SIGSEGV`（二次启动却正常）。
5. **小米 / Android 17 功耗实测不要依赖 `dumpsys battery` 电流，统一用 Perfetto `android.power`**
   - 现代 Android / HyperOS 往往屏蔽了非 root `dumpsys battery` 瞬时电流读数；通过 `perfetto` 采集 `android.power`（`BatteryCounters` = TracePacket field 38, `current_ua` = field 3）+ 实时电压计算瓦数，直接运行 [perf/measure_power.sh](perf/measure_power.sh)。
6. **高刷 LTPO 屏必配 `Surface.setFrameRate` + 回合制静默降帧**
   - 仅在引擎内锁 60 FPS 不够，屏幕可能仍在 120 Hz 空刷。Android 11+ 调用 `Surface.setFrameRate(fps, FRAME_RATE_COMPATIBILITY_FIXED_SOURCE)` 配合 4 秒无触控静默降至 30 FPS（触屏 2ms 内秒回），可将 3D 战棋整机战斗功耗压到 `2.1 W` 左右。
7. **Adreno 840（现代 Tiled GPU）对 2013 年 UE3 GLES2 阴影与纹理格式有两大坑**
   - `appGetAndroidTextureFormatName()` 在 Adreno 840 上优先命中 `_DXT`（S3TC），瘦身 OBB 前务必实机确认再剔除其余三套 `.tfc`；
   - UE3 遗留 `MobileModShadows` + `MobileSceneDepthResolveForShadows` 在现代 Adreno 驱动下拖动镜头必闪，直接对齐原版 Android 官方 `DynamicShadows=False` 既零闪烁又省电。
8. **Unity IL2CPP 调试桥绝不盲猜字段偏移或参数类型**
   - 只要 `libil2cpp.so` 导出了标准 `il2cpp_*` C API，先用 `il2cpp_method_get_param` + `il2cpp_type_get_name` 打印全类精确 C# 签名（防止把 `Int32` 货币当 `Boolean` 开关清零），零修改原 `libil2cpp.so`。
9. **调试浮标 UI 黄金形态：单击直开 + 贴边吸附 + 单页 3 列零滚动**
   - 避免两层展开、避免悬浮在右上角压住原生暂停/结束回合按钮、避免 `ScrollView` 上下翻找；固定 `20×48dp` 半透明贴边耳标（上下拖 + 左右吸 + 过场隐藏）+ 单击直开单页 3 列面板 + 实时状态回读，体验最佳。
10. **Android 14+ / 17 升级安装始终用 `adb install -r` 且死守本地签名密钥**
    - Scoped Storage 阻止非 root `adb` 直接读 `Android/data`，保留同一 `~/.local/share/.../offline.p12` 即可无限次无损覆盖升级并保留战役存档。
