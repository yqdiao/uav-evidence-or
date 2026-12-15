# 风迹 · 无人机巡检研究台

在固定信息截止时点，查看历史灾情通报，比较不同风情景下的无人机部署、巡检顺序与到达时间。软件用澳门历史事件演示两阶段风险规避优化，提供本地地图、命令行和可核对的计算记录。

[快速启动](#快速启动) · [操作指南](#操作指南) · [复现实验](#复现实验) · [65 窗口结果](studio/windows_r.csv) · [中文论文](manuscript/main.pdf) · [数据与原始文件](DATA.md) · [历史实验](docs/research.md)

![风迹桌面工作台，泰利窗口的风险指标、两架无人机路线、风向和回放时间轴](docs/images/workspace.png)

**这张图使用历史风样本和假设点位。** 通报来自政府公开网页，背景风来自 ERA5 再分析，目标与基地为仿真坐标。首屏的四个目标与通报抽取结果独立。结果用于算法与数据流程研究，不可作为真实飞行指令。

## 通报驱动的 LBBD 实验

在「实验设置」中选择「通报道路 · LBBD」与卡努 2017-08，查看两条街道的原句、OSM 代理位置和最优性间隙。若允许内港区域代理，另有 7 个窗口可以求解。默认首屏仍为独立演示，切换新模式后才会使用通报编译出的地点。

[操作、来源、复现与限制](studio/macau/README.md) · [65 窗口筛查](studio/macau/replay/summary.csv) · [卡努 150 情景](studio/macau/replay/2017-08-150.json)

![通报道路条件实验](docs/images/roads.png)

## 快速启动

推荐 Python 3.13，已在 macOS、Python 3.13.4 和 NumPy 2.4.6 下测试。以下命令在 macOS 或 Linux 终端中执行。默认使用本地规则，**无需 DeepSeek 密钥**。

```bash
git clone https://github.com/yqdiao/uav-evidence-or.git
cd uav-evidence-or
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r studio/requirements.txt
python -B studio/server.py --open
```

浏览器访问 [本机工作台](http://127.0.0.1:8765/)。运行期间保持终端打开，按 Ctrl+C 停止。Windows 可用 `py -3.13 -m venv .venv` 建环境并在 PowerShell 运行 `.\.venv\Scripts\Activate.ps1`，之后执行上面的安装和启动命令。Mac 用户安装依赖后也可双击 [启动巡检研究台.command](启动巡检研究台.command)。

服务只监听本机，按单用户、单标签页设计。地图会从 OpenStreetMap 加载当前视野的瓦片。无网络时可以使用命令行，也可在网页图层中选择无底图。数据与数值计算在本机完成。

## 操作指南

| 想做什么 | 操作及结果 |
| --- | --- |
| 查看历史通报 | 打开「实验设置」，选择事件与 R 规则，点击「运行实验」。在「通报证据」查看原句、发布时间、来源与诊断结果。 |
| 比较风情景 | 点击左侧损失柱或地图左上角风情景。第一阶段驻机不变，第二阶段路线、时间与能耗随情景更新。概率见风情景控件，柱高代表损失。 |
| 检查到达和返航 | 点击无人机行突出显示航线。拖动底部时间轴或播放。菱形标出到达时刻，时间按分秒显示。超过两分钟的到达标为暖色。 |
| 用通报地名做条件仿真 | 打开「通报布点」，按提示点选 1–4 个不同位置后重算。仅当提取到实况地名时可用。手动位置属于研究假设。 |
| 核查和保存 | 「求解审计」列出驻机组合、割和上下界。「导出」可保存完整实验 JSON 或当前情景 GeoJSON。切换实验前先导出，服务不长期保存结果。 |

<details>
<summary>查看 30 个风情景与手机界面</summary>

![30 情景下切换至最后一个代表风](docs/images/scenarios-30.png)

<img src="docs/images/mobile.png" width="310" alt="手机端地图与回放工具">

地图数据 © [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright)。地图组件采用 [Leaflet](studio/vendor/LICENSE)。

</details>

## 复现实验

下面的命令从仓库根目录执行。记录 `git rev-parse HEAD` 以标明代码与数据版本。默认路径不会请求付费模型。

### 1. 复现桌面示例

```bash
python -B studio/cli.py 2023-01 > talim.json
python -B studio/cli.py 2023-01 --field stats
python -B studio/test_engine.py
```

泰利窗口的探索性截止时点为 2023 年 7 月 18 日 12 时（澳门时间）。66 篇时间候选中匹配 45 个片段，界面按规则选取前 6 个。历史训练风共 975 小时，933 小时位于可作业风域。使用随机种子 42 成对抽样 5,000 次，以前 800 个样本组成选择池，缩减为 6 个代表风，按全部 5,000 次分配赋权。

| 默认设置 | 应得到的结果 |
| --- | --- |
| 4 个固定目标、3 个候选基地、2 架无人机，每架 90 Wh | B2、B3 各驻机 1 架，JSON 的零基索引为 `[1, 2]` |
| 期望损失 | 0.55884377 |
| CVaR，置信水平 0.90 | 0.58452097 |
| 期望损失 + 0.5 × CVaR | 0.85110426 |

每次运行的生成时间和耗时会变化。比较数值字段即可。测试脚本检查 65 个窗口的时点条件，并用相同的二阶段求解函数、独立的一阶段枚举和加权尾部算法检查 4 组风险与电池设置。

### 2. 复核独立演示布局的全部窗口

```bash
python -B studio/replay_windows.py
python -B studio/replay_windows.py --output my_windows.csv
```

第一条命令重新计算并逐行比对 [windows_r.csv](studio/windows_r.csv)。第二条可选，写入新的文件名，已有文件不会被覆盖。[脚本](studio/replay_windows.py)同时执行两项彼此独立的检查。

- **通报筛查**。65 个窗口中 56 个命中水浸关键词，共 1,402 个片段。按界面每窗最多 6 句筛查，3 个窗口得到实况地名。用同一套 R 规则扫描全部命中句后，5 个窗口得到实况地名，仍无记录通过当前的地理登记与事件关联筛选。CSV 的 `observed_place_strings` 统计前六句中不同地名数，`all_segments_with_place` 统计全量中含实况地名的句数。两者都不代表经核验的任务数。零命中不能推出没有灾情。
- **固定布局下的历史风回放**。保持同一组假设基地、目标与设备，仅随截止时点重建历史训练风。64 个窗口可解，均选择 B2、B3。最早的 2017-01 缺少更早样本，保留为 `no_training_wind`。即使某窗口没有通报，独立算例仍可求解。训练窗口彼此重叠，这些结果不能证明真实灾情下的部署收益或多智能体优越性。

### 3. 校验归档和原始数据

```bash
python -B verify.py
python -B corpus/check.py
python -m pip install -r requirements-replay.txt -r corpus/requirements.txt
python -B replay_raw.py
python -B corpus/replay.py
```

前两项检查分发文件摘要、文稿引用、语料与事件关联。后两项从本地原始文件核对 IBTrACS 编号、ERA5 风矢量、16 份原开发通报和 2,417 份新增网页。若需重新联网采集，请另建工作副本并参考[采集与去重说明](corpus/README.md)。

### 4. 可选的浏览器测试

保持本地服务运行，在第二个已激活环境的终端执行。测试会替换服务内存中的当前算例，请先导出结果。测试只使用 R 规则。

```bash
python -m pip install playwright==1.60.0
python -m playwright install chromium
python -B studio/ui_test.py
```

程序会打印截图目录。测试覆盖桌面、手机、30 个情景、地图选点、回放、导出、缺风与不可行状态。

## 可选的 DeepSeek 诊断

在仓库的**上一级目录**创建 `.uav-deepseek.env`，仅在本地填写。不要把密钥放入代码、截图、提交或 Issue。

```dotenv
DEEPSEEK_API_KEY=
DEEPSEEK_MODEL=deepseek-flash
```

| 模式 | 每次有命中片段的分析 | 费用边界 |
| --- | --- | --- |
| R | 本地规则 | 无 DeepSeek 请求 |
| S | 一次地点与状态抽取 | 最多 1 次生成 |
| M | 同一模型分别抽取、独立核验，分歧暂缓 | 最多 2 次生成 |

「检查连接」只查询模型目录。S/M 会发送最多 6 条公开片段，每条最多 420 个字符，外加编号和提示词。每次请求的输出上限为 1,400 tokens。重新运行 S/M 可能重复计费，前一次请求成功后即使后续解析失败也可能产生费用。网页会先确认，命令行须显式提供 `--paid`。没有累计金额硬限额。导出 JSON 的 `usage` 只覆盖成功返回并保留的运行，实际消费以[平台账单](https://platform.deepseek.com/)和[官方价格](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)为准。切换已有风情景、回放与地图点选重算均不调用模型。

## 数据和模型边界

| 输入或模块 | 本版本的处理 |
| --- | --- |
| [政府通报](corpus/v1/README.md) | 2017–2025 年，65 个影响窗口，2,433 份网页快照，去重后 2,393 条。包含早期 16 条，不能重复相加。5 个沿用开发时点，60 个使用事后目录结束日中午作为探索时点。 |
| [风场与时点](catalog/hourly_wind.csv) | 64 个 IBTrACS 编号，1,625 条逐小时区域 10 米风。排除同风暴、未结束窗口、截止后与留出记录。模型使用可作业风域内的静态情景，未将目标事件后续实况作为输入。 |
| [地理登记](output/next_stage_campaign_v4_20261009/data/geography_registry.json) | 原演示有 3 个设施代理位置。新增[地名索引](studio/macau/source.json)覆盖道路、设施与地名，供独立的通报模式与搜索使用。区域性表述不能唯一确定现场坐标，未建立完整的历史必检清单。 |
| [网页求解器](studio/engine.py) | 固定两架同型机、三个假设基地，枚举 6 种驻机组合，按情景枚举访问顺序、两机任务分配与架次切分。使用有限组合上的点割与不可行排除割。任务增加后枚举量快速上升。 |
| [论文模型](manuscript/sections/04_mathematical_model.tex)与[完整 LBBD 推导](manuscript/sections/05_lbbd_algorithm.tex) | 网页另有[固定基地数 LBBD 求解器](studio/paper_solver.py)，使用完整路线的小规模特例，详见[数值假设](studio/README.md)。[旧版开发实验](output/next_stage_campaign_v4_20261009/执行报告.md)另有 9 架机、4 个抽象基地的条件实验，配置不同，不能混用结果。 |

后续需要扩充道路和设施名录，按事件核验实况、恢复、重复与坐标，冻结共同任务清单，再接入大规模求解与独立样本外评价。尚无人工参考集，不报告语义准确率或实际救灾成效。

[研究框架图](framework.svg) · [七个项目 Skills](.agents/skills) · [历史实验与文稿编译](docs/research.md) · [原始文件溯源](DATA.md) · [风场管道](typhoon_wind_pipeline)
