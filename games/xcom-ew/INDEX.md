# 目录与版本索引

## 开发与交接

| 需求 | 入口 |
| --- | --- |
| 并行分工、构建、验收和回退 | [收板与交接手册](docs/收板与交接手册.md)、[Agent 约定](AGENTS.md) |
| 单项任务 | [交接模板](docs/templates/任务交接.md)、[开发脚手架交接](docs/交接/开发脚手架.md) |
| 版本收板 | [收板模板](docs/templates/版本收板.md)、[PC 0.9.0 收板记录](docs/收板记录/PC-0.9.0.md) |
| 本机工具 | [统一入口](dev)、[任务登记](tools/claims.py)、[副本与输入清单](tools/pc_snapshot.py)、[验收步骤](tools/dev.py) |
| 本机证据 | [独立运行目录](data/dev-runs/)、[旧归档校验](tools/verify_local.py) |

## 当前项目（路线 A · Android 1.7.0 真机增强）

| 工作 | 位置 |
| --- | --- |
| 当前交接与收板结论 | [HANDOFF.md](HANDOFF.md) |
| Android 1.7.0 构建与校验 | [build.py](build.py)、[verify.py](verify.py)、[rebuild.sh](rebuild.sh)、[enhance.py](enhance.py) |
| 全息 UI、贴边调试与 GLES2 滤镜 | [XComUi.java](XComUi.java)、[Advanced.java](Advanced.java)、[DebugOverlay.java](DebugOverlay.java)、[GameApp.java](GameApp.java)、[xcomdebug.c](xcomdebug.c) |
| 全量汉化与 `patch.obb` 瘦身 | [localize.py](localize.py)、[patch_obb.py](patch_obb.py)、[translations_reports.py](translations_reports.py)、[translations_voice.json](translations_voice.json) |
| 存档备份脚本 | [tools/backup_saves.sh](tools/backup_saves.sh) |
| 原始安装包与交付归档 | [原始安装器](data/source/)、[所有版本](releases/XCOM-K90/)、[Android 说明](docs/Android-1.7.0.md) |

## 历史工程

各代使用相对路径互相引用。保留原目录名称，版本号用于标识实际交付。

| 阶段 | 开发目录 | 交付与证据 |
| --- | --- | --- |
| 设备功耗与方案比较 | [配置核对](performance_check.py) | [K90 实测数据](releases/XCOM-K90/性能评估-20261212/)、[架构与帧率](releases/XCOM-K90/性能评估-20261212/K90-重制架构与帧率方案.html) |
| 街区原型 | [Vulkan](renderlab/native/)、[Unity](renderlab/unity/)、[公共工具](renderlab/README.md) | [首轮实测](releases/XCOM-K90/汉堡街区-首轮实测/) |
| 小队模型与动作 | [cast](renderlab/cast/) | [小队动作](releases/XCOM-K90/汉堡街区-小队动作/) |
| 小队控制 | [patrol](renderlab/patrol/) | [小队控制](releases/XCOM-K90/汉堡街区-小队控制/) |
| 0.4.1 原生战役 | [campaign](renderlab/campaign/) | [汉堡行动](releases/XCOM-K90/汉堡行动-原生战役/) |
| 0.5.0 | [voyage](renderlab/voyage/) | [双篇战役](releases/XCOM-K90/双篇战役-0.5.0/) |
| 0.6.0 | [dispatch](renderlab/dispatch/) | [初次接触](releases/XCOM-K90/初次接触-0.6.0/) |
| 0.7.0 | [command](renderlab/command/) | [战役指挥部 0.7](releases/XCOM-K90/战役指挥部-PC-0.7.0/) |
| 0.8.0 | [refit](renderlab/refit/) | [战役指挥部 0.8](releases/XCOM-K90/战役指挥部-PC-0.8.0/) |
| 0.9.0 | [horizon](renderlab/horizon/) | [战役指挥部 0.9](releases/XCOM-K90/战役指挥部-PC-0.9.0/) |
