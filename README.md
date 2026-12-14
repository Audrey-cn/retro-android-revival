<p align="center">
  <img src="assets/hero-banner.png" alt="Retro Android Revival Hero Banner" width="100%" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Android-17%20Verified-3DDC84?style=flat-square&logo=android&logoColor=white" alt="Android 17" />
  <img src="https://img.shields.io/badge/Engines-UE3%20%7C%20Unity%20IL2CPP-00E5FF?style=flat-square" alt="UE3 and Unity IL2CPP" />
  <img src="https://img.shields.io/badge/XCOM%2060FPS-2.11W%20(%E2%88%9278%25)-FF38A8?style=flat-square" alt="XCOM 2.11W" />
  <img src="https://img.shields.io/badge/License-MIT%20(Patches%20Only)-7C3AED?style=flat-square" alt="MIT License" />
</p>

<p align="center">
  面向现代 Android 旗舰机（Android 16/17 · 高刷 LTPO 屏 · Snapdragon 8 Elite / Adreno 840）的<br />
  <strong>经典移动游戏兼容性适配、极低功耗优化与长期保存研究仓库</strong>
</p>

> **合规边界**：本仓库仅包含原创兼容补丁源码、运行时覆盖层、构建与功耗基准脚本及技术文档，**不包含任何第三方受版权保护的游戏安装包、OBB、素材或签名密钥**。详情见 [LEGAL.md](LEGAL.md) 与 [LICENSE](LICENSE)。

---

## 实机展示 · On-Device Showcase

| XCOM: Enemy Within — 地下基地全景（60 FPS · `1.84 W`） | XCOM: Enemy Within — 3D 战术夜战（CAS+ACES · `2.11 W`） |
| :---: | :---: |
| <img src="assets/xcom-base.jpg" alt="XCOM Base View" width="100%" /> | <img src="assets/xcom-battle.jpg" alt="XCOM 60 FPS Battle" width="100%" /> |
| **Beat Da Beat 1.0.0 — 星空 DJ 像素主界面** | **Beat Da Beat 1.0.0 — 关卡实机游玩（`2.29 W`）** |
| <img src="assets/bdb-title.jpg" alt="Beat Da Beat Main Menu" width="100%" /> | <img src="assets/bdb-gameplay.jpg" alt="Beat Da Beat Live Gameplay" width="100%" /> |

---

## 已收录与实机验收项目

所有项目均在 **Redmi K90 Pro Max（Android 17 / 2608×1200 / Adreno 840）** 上完成真机截图、功能与 10 秒 Perfetto 功耗验收：

| 游戏 | 引擎 / 架构 | 核心改造 | K90 实测功耗（10s Perfetto） | 文档入口 |
| --- | --- | --- | --- | --- |
| **XCOM: Enemy Within (1.7.0)** | UE3 / `armeabi-v7a` | 60/90 FPS + `FRingBuffer` 忙等修复 + LTPO/静默降帧；GLES2 CAS+ACES 滤镜；16:9 满屏零裁切；首次冷启动零闪退 & 锁屏秒回；全量中文 + 717 语音字幕；`-57%` 瘦身（无损过场）；全息「高级」面板 & 贴边单页 `DEV`（基地 HUD 即刻刷新） | 战斗 **`2.11 W`**（`35.8 °C`）<br>基地 **`1.84 W`**（`35.1 °C`）<br>（对比原版 30 FPS `9.53 W` 降 **78%–81%**） | [games/xcom-ew](games/xcom-ew/README.md) |
| **Beat Da Beat (1.0.0)** | Unity IL2CPP / `arm64-v8a` | 正式版命名（`Beat Da Beat` `1.0.0`）；零修改 `libil2cpp.so` 的标准 IL2CPP 运行时反射桥接；电音霓虹贴边吸附单页 3×3 调试面板（实时回读金币/货币/速度与开关状态） | 实测 **`2.29 W`**（`36.0 °C`） | [games/beat-da-beat](games/beat-da-beat/README.md) |

---

## 仓库结构

```text
retro-android-revival/
├── README.md                 # 仓库首页与实测总览
├── LICENSE                   # MIT 许可证（仅适用于本仓库原创代码）
├── LEGAL.md                  # 版权边界、非商业研究声明与授权说明规范
├── .gitignore                # 严格隔离原始安装包、OBB、产物 APK、密钥与缓存
├── assets/                   # 首页横版 Hero Banner 与轻量实机截图
├── shared/
│   ├── apk_patch.py          # 通用二进制 AXML（resourceId 升序）+ resources.arsc 改名 + 签名对齐工具
│   ├── ANDROID17_PLAYBOOK.md # Android 17 / Adreno 840 老游戏复活 10 条实战避坑铁律
│   ├── bridges/
│   │   └── il2cpp_bridge_template.c  # Unity IL2CPP ARM64 零偏移反射与方法签名枚举模板
│   └── perf/
│       └── measure_power.sh  # 跨游戏通用 10 秒 Perfetto 电池功耗 & 温度测量脚本
├── games/
│   ├── xcom-ew/              # XCOM: Enemy Within 1.7.0 补丁与构建脚本
│   └── beat-da-beat/         # Beat Da Beat 1.0.0 补丁与构建脚本
└── (以下目录已 .gitignore，仅保存在本机)
    ├── data/source/          # 用户自备的原始正版 APK / OBB
    ├── releases/             # 本地签名的最终可安装 APK 产物
    └── local/                # 临时构建缓存与个人存档备份
```

---

## 快速开始

### 环境依赖（macOS）
- JDK 8+ / Android SDK Build-Tools 36 / Android NDK（ARMv7 & ARM64 Clang）
- Python 3.9+、`adb`
- 本机签名密钥（默认路径 `~/.local/share/xcom-android17/offline.p12`）

### 通用 10 秒真机功耗基准
手机亮屏停留在游戏目标画面后执行：

```zsh
./shared/perf/measure_power.sh 10000
```

脚本将通过 Perfetto `android.power` 以 250ms 周期采样真实电池电流并结合实时电压/温度输出平均瓦数（W）与峰值电流（mA）。

---

## 接入新游戏的约定

1. 在 `games/<game-slug>/` 下独立维护该游戏的补丁源码、`build.py` 与 `README.md`（若项目拥有版权方明确授权，需在对应 `README.md` 中写明授权范围）。
2. 所有原始安装包与提取资产仅放于本机 `data/source/<game-slug>/`，最终签名产物输出至 `releases/`，严禁将任何第三方二进制提交至 Git。
3. 每次面向真机交付的新版本必须同步运行 `./shared/perf/measure_power.sh` 记录实测功耗与温度。
