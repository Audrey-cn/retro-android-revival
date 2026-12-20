<p align="center">
  <img src="assets/hero-banner.png" alt="Retro Android Revival Hero Banner" width="100%" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Android-17%20Verified-3DDC84?style=flat-square&logo=android&logoColor=white" alt="Android 17" />
  <img src="https://img.shields.io/badge/Engines-UE3%20%7C%20Unity%20IL2CPP-00E5FF?style=flat-square" alt="UE3 and Unity IL2CPP" />
  <img src="https://img.shields.io/badge/XCOM%20battle-2.11%20W%20in%2010%20s-FF38A8?style=flat-square" alt="XCOM battle, 10-second estimate, 2.11 W" />
  <img src="https://img.shields.io/badge/License-MITNC%201.0%20(Original%20work%20only)-7C3AED?style=flat-square" alt="MITNC-1.0 for original work only" />
</p>

<p align="center">
  面向现代 Android 旗舰机（Android 16/17 · 高刷 LTPO 屏 · Snapdragon 8 Elite / Adreno 840）的<br />
  <strong>经典移动游戏兼容性适配、极低功耗优化与长期保存研究仓库</strong>
</p>

请自备原版 APK 和 OBB。仓库提供补丁、构建脚本、实机截图与测量方法。授权范围见 [LEGAL.md](LEGAL.md) 与 [LICENSE](LICENSE)。

> **离线测试签名**　仓库含[公开共享的测试密钥](shared/signing/README.md)。任何人都能使用它，签名相同无法证明 APK 来自维护者。个人密钥和正式发布密钥应保存在仓库外。

---

## 实机展示 · On-Device Showcase

| XCOM: Enemy Within — 地下基地全景（60 FPS 档 · `1.84 W`） | XCOM: Enemy Within — 3D 战术夜战（CAS+ACES · `2.11 W`） |
| :---: | :---: |
| <img src="assets/xcom-base.jpg" alt="XCOM Base View" width="100%" /> | <img src="assets/xcom-battle.jpg" alt="XCOM 60 FPS Battle" width="100%" /> |
| **Beat Da Beat 1.0.0 — 星空 DJ 像素主界面** | **Beat Da Beat 1.0.0 — 关卡实机游玩（`2.29 W`）** |
| <img src="assets/bdb-title.jpg" alt="Beat Da Beat Main Menu" width="100%" /> | <img src="assets/bdb-gameplay.jpg" alt="Beat Da Beat Live Gameplay" width="100%" /> |

---

## 已收录与实机验收项目

下表汇总 **Redmi K90 Pro Max（Android 17 / 2608×1200 / Adreno 840）** 的历史记录。功耗为 [10 秒电池侧估算](shared/perf/measure_power.sh)，原始 Perfetto 轨迹未随仓发布。

XCOM 两个场景均与同一项 30 FPS 基线 `9.53 W` 比较。测试版选择 60 FPS 档，同时启用滤镜、LTPO 和静默降帧。百分比反映两组配置的差异，无法单独归因于某项改动。

| 游戏 | 引擎 / 架构 | 核心改造 | K90 电池侧估算（10 秒） | 文档入口 |
| --- | --- | --- | --- | --- |
| **XCOM: Enemy Within (1.7.0)** | UE3 / `armeabi-v7a` | 30 / 60 / 90 FPS 档位、忙等修复与静默降帧，CAS+ACES 滤镜、冷启动和后台恢复调整、中文与语音字幕 | 战斗 **`2.11 W`**（`35.8 °C`）<br>基地 **`1.84 W`**（`35.1 °C`）<br>（分别低 **77.9%** 和 **80.7%**） | [games/xcom-ew](games/xcom-ew/README.md) |
| **Beat Da Beat (1.0.0)** | Unity IL2CPP / `arm64-v8a` | IL2CPP 运行时反射桥接，调试面板实时回读状态 | 关卡 **`2.29 W`**（`36.0 °C`） | [games/beat-da-beat](games/beat-da-beat/README.md) |

---

## 仓库结构

```text
retro-android-revival/
├── README.md                 # 仓库首页与实测总览
├── LICENSE                   # MITNC-1.0（仅限有权重新授权的自有部分）
├── LEGAL.md                  # 版权边界、第三方材料与旧版授权
├── .gitignore                # 忽略本地安装包、OBB、构建产物与个人密钥文件
├── assets/                   # 首页横版 Hero Banner 与轻量实机截图
├── shared/
│   ├── apk_patch.py          # 通用二进制 AXML（resourceId 升序）+ resources.arsc 改名 + 签名对齐工具
│   ├── ANDROID17_PLAYBOOK.md # Android 17 / Adreno 840 老游戏复活 10 条实战避坑铁律
│   ├── signing/              # 公开的离线测试签名与说明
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

构建 XCOM 还需要公开仓库未提供的四个源文件及指定字体，详见[构建前置条件](games/xcom-ew/HANDOFF.md#常用构建与验证命令)。

### 环境依赖（macOS）
- JDK 8+ / Android SDK Build-Tools 36 / Android NDK（ARMv7 & ARM64 Clang）
- Python 3.9+、`adb`
- [XCOM](games/xcom-ew/build.py#L176-L179) 与 [Beat Da Beat](games/beat-da-beat/build.py#L17) 构建脚本默认从本机目录读取签名材料，仓库中的共享测试密钥不会自动启用。

### 通用 10 秒真机功耗基准
手机亮屏停留在游戏目标画面后执行：

```zsh
./shared/perf/measure_power.sh 10000
```

[脚本](shared/perf/measure_power.sh)向 Perfetto `android.power` 请求每 250 ms 采一次电池电流，采样结束后读取一次电压和温度。取电流绝对值的平均数乘以该电压，得到电池侧功耗估算。例如战斗记录的 `513.7 mA × 4.100 V ÷ 1000 ≈ 2.11 W`。复测时请同时记录场景、帧率档位、屏幕亮度和充电状态。

---

## 接入新游戏的约定

1. 在 `games/<game-slug>/` 下独立维护该游戏的补丁源码、`build.py` 与 `README.md`（若项目拥有版权方明确授权，需在对应 `README.md` 中写明授权范围）。
2. 所有原始安装包与提取资产仅放于本机 `data/source/<game-slug>/`，最终签名产物输出至 `releases/`，严禁将任何第三方二进制提交至 Git。
3. 每次面向真机交付的新版本必须同步运行 `./shared/perf/measure_power.sh` 记录实测功耗与温度。

## 维护者立场与许可

我支持开放研究，反对 [Anthropic 对语言模型预训练研究采取的内外差别政策](https://www.anthropic.com/news/expanding-safeguards-ai-research)。从下一版 Opus 开始，公开模型将限制这类研究，内部研究模型却不受同样限制。

本次变更起，只有维护者有权重新授权的原创脚本、Java/C 覆盖层和文档采用 [MIT + NO CLAUDE 1.0](LICENSE)（MITNC-1.0）。源码可见，许可不符合 OSI 开源定义。[许可范围和旧版授权](LEGAL.md)说明了哪些内容不在本次变更内。

独立用户为自身与 Anthropic 无关的目的可以自行选择工具，仍须遵守[第 2 条](LICENSE)。不得向被排除方转授、转让、出售或明知而提供受限作品。使用工具不授予 Anthropic 或其关联方留存、训练、评测、蒸馏或以其他方式使用作品的权利。
