# 风迹 · 无人机巡检研究台

在固定信息截止时点，查看历史灾情通报，比较不同风情景下的无人机部署、巡检顺序与到达时间。软件用澳门历史事件演示两阶段风险规避优化，提供本地地图、命令行和可核对的计算记录。

[快速启动](#快速启动) · [操作指南](#操作指南) · [复现实验](#复现实验) · [65 窗口结果](studio/windows_r.csv) · [中文论文](manuscript/main.pdf) · [数据与原始文件](DATA.md) · [历史实验](docs/research.md)

## 新布点上的定价与分阶段配额复验

[复验数据和重跑协议](studio/phase/) · [配对差值](studio/phase/effects.csv) · [用时记录](studio/phase/timing.csv) · [本地地图示例](http://127.0.0.1:8776/fleet?seed=104729&n=100)

三个新布点种子、四个规模，每个实例按正反顺序运行四种策略各两次。各组保留分侧 CVaR 权重。下表报告 300 秒轨迹的三个截点，达标数按每组 24 次运行统计。

| 策略 | 15 秒 | 60 秒 | 300 秒 | 达标 |
|---|---:|---:|---:|---:|
| 原联合策略 | 9.265% | 8.587% | 8.121% | 6 |
| 仅分阶段 | 9.285% | 8.613% | 8.127% | 6 |
| 仅强化定价 | 9.373% | 8.452% | 7.742% | 10 |
| 两项结合 | 9.354% | 8.488% | 7.745% | 10 |

20、30、50 目标的终值主要受益于定价强化。100 目标仍约 12.3%。固定比例分阶段没有稳定的额外收益。计时截点按已提交的界统计，执行中批次可能推迟程序退出。地图中的复验组从共同首轮方案出发，可在协同搜索面板切换三种新策略。在线运行有四个工作进程，与单条单进程的归档时限结果分开显示。

## 协同搜索与限时认证

[实验协议与开源工作对照](studio/SEARCH.md) · [复现实验](studio/MAP.md) · [逐片段证据台账](studio/evidence_ledger.jsonl) · [协同搜索源码](studio/cooperative.py)

在地图中选择受控布点，点击「协同搜索」。可选择固定配额、动态配额、分侧尾部权重和联合策略，观察逐轮任务分配、上下界及间隙。在线模式使用四个工作进程。批量消融使用每条轨迹一个进程，四个任务依次执行，按墙钟时间比较任务分配和情景排序。历史通报仅用于检验输入的可追溯性。人工标注尚未开展。

[40 例配对实验](studio/factorial/) · [480 个截点](studio/factorial/results.csv) · [界的贡献分解](studio/factorial/effects.csv) · [复核清单](studio/factorial/audit.csv)

| 共同检查点续算 | 15 秒平均间隙 | 60 秒 | 300 秒 | 300 秒内达标 |
|---|---:|---:|---:|---:|
| 固定配额 | 10.709% | 9.309% | 8.797% | 14/40 |
| 动态配额 | 10.189% | 9.319% | 8.806% | 14/40 |
| 固定配额与尾部排序 | 10.244% | 9.251% | 8.750% | 14/40 |
| 动态配额与尾部排序 | 9.976% | 9.243% | 8.752% | 14/40 |

15 秒时联合策略相对普通固定策略在 32 例中有更小的间隙。到 300 秒两者配对差值中位数为零。每种组合仅运行一次，三个时点来自同一轨迹。结果反映早期搜索进展，不能据此推断普遍加速或多核加速比。

![协同搜索界面](docs/images/coop-live.png)

## 科研地图 · 通报诊断与并行情景求解

[打开地图](http://127.0.0.1:8776/fleet) · [启动器](启动科研地图.command) · [操作与费用说明](studio/MAP.md) · [65 个窗口求解结果](studio/mission_windows.csv)

在 macOS 或 Linux 安装 C++17 及扩展依赖后运行 `python3 -B studio/server.py --port 8776 --map`。点击「通报实验 · DeepSeek」，可选离线归档或按批确认付费。地图入口单独管理缓存和 0.50 元累计估算限额。推荐先用卡努查看证据，切换海高斯比较风险偏好，再用马鞍查看续航不可达原因。

![通报到部署](docs/images/mission.png)

## 论文第六节 · 独立布点验证

[正文与表格](manuscript/sections/06_experiments.tex) · [长时求解与核验](studio/PAPER6_LONG.md) · [其他实验](studio/PAPER6.md) · [逐例上下界](studio/paper6_long/bounds.csv) · [逐批日志](studio/paper6_long/stages.csv) · [原始档案及路线](studio/paper6_long/) · [追加搜索](studio/paper6_long/supplement.csv)

|目标数|开发组终值|新增组 6 秒|新增组同深度终值|同深度达标|额外搜索后达标|
|---:|---:|---:|---:|---:|---:|
|20|3.02%|10.47%|2.68%|4/5|5/5|
|30|4.94%|13.13%|3.84%|3/5|3/5|
|50|7.96%|33.55%|7.59%|3/5|5/5|
|100|8.93%|53.21%|8.52%|5/5|5/5|

每格按五个布点的相对间隙等权平均。新增种子为 3109、4253、5521、6827 和 7919，复用开发组的道路候选池、训练风及完整搜索规则。各组的 6 秒对照与长时程序独立启动。20 和 30 目标以低于 5% 为门槛，50 和 100 目标以低于 10% 为门槛。20 个新增实例中 3 个达到绝对容差 1e-6。仅对未达门槛的五例增加搜索，单列追加结果。当前批处理结果可从上方链接下载，科研地图可切换开发组及独立组同深度主实验。

本次修正了单机枚举超限时的完成标志，新增主实验全部重跑，开发组保存的定价见证及完整阈值检查均通过重放。可在仓库根目录运行 `python3 -B studio/paper6_long_report.py --check` 核对主表。

## 强化版机队回放与求解实验

[本地地图](http://127.0.0.1:8765/fleet) · [方法与复现](studio/ADVANCES.md) · [详细实验](studio/advances/REPORT.md) · [逐例上下界](studio/advances/bounds.csv) · [88 次限时试验](studio/advances/timing.csv) · [风分布偏移](studio/advances/shift.csv)

![风迹离线机队地图，30 个目标，布点种子 911](docs/images/field.png)

启动后点击「科研地图」，按目标数、布点种子、风险偏好与风情景切换路线。时间轴展示三架飞机的位置、目标到达和返航情况。按机号聚焦，选择目标查看街道与到达时间，下载 GeoJSON 可在 GIS 软件中复核。

|目标数|前版平均间隙|强化版平均间隙|强化版最大间隙|
|---:|---:|---:|---:|
|20|8.84%|3.02%|6.72%|
|30|13.35%|4.94%|5.85%|
|50|12.58%|7.96%|9.78%|
|100|16.25%|8.93%|9.97%|

五个种子等权，使用两架 A 型和一架 B 型，基地容量为 1、2、1、2。强化版延续前版下界和路线搜索。表中投入随难度变化。另有 6 秒冷启动和 20 秒共同起点试验。留出风固定部署后重排航线，观察到 1 组部署变化，结论限于这批受控算例。未开展人工标注。

## 异质机队与并行 LBBD（前版归档）

[打开本地实验](http://127.0.0.1:8765/lab#parallel) · [完整报告](studio/parallel/REPORT.md) · [算法与复现](studio/PARALLEL.md) · [逐组上下界](studio/parallel/bounds.csv) · [300 组策略](studio/parallel/policies.csv)

![按种子、目标规模、容量和风险设定检查上下界](docs/images/parallel.png)

四个候选基地配置两架 A 型和一架 B 型无人机。固定容量 (1,2,1,2)、α = 90%、λ = 0.5，五个种子在 20、30、50、100 目标下的平均相对间隙分别为 8.84%、13.35%、12.58%、16.25%。10 目标全部达到绝对容差，其他规模保留可行解和有效界。每组沿用同一训练风分布，目标是受控道路布点，未开展人工标注。实验中心可切换配置、下载记录或离线重跑前两轮。

## 风险敏感性、机型与基地容量

[本地交互实验](http://127.0.0.1:8765/lab#frontier) · [前期计算报告](studio/frontier/REPORT.md) · [算法与复现](studio/FRONTIER.md) · [精确定价](studio/frontier/exact.csv) · [风险网格](studio/frontier/sensitivity.csv) · [风场原件](studio/frontier/cds.json)

![选择参数后查看驻机变化和样本外损失](docs/images/frontier.png)

在 125 组受控十目标回测中，置信水平 90% 时有 122 组的风险中性部署同时实现最低训练 CVaR。风险权重取 0.5 时，其余三组改变驻机，其中两组留出尾损升高。可在风险实验页逐格比较 40 种设置，下载临界权重、逐场剔除结果和路线。原有 37 个风暴编号反复用于不同配置。

新增 1,224 次精确分支定价与动态规划对照。另对 4 个候选基地、3 架机、种子 42 进行预算受限的全组合搜索。异质机队、可共址、100 目标的相对间隙由 30.34% 降至 18.23%，未证明最优。该结果不能外推至全部配置。

安装基础依赖后运行 `python3 -B studio/verify_frontier.py`。深度核验和重跑需要 C++17 和扩展依赖。此轮优化与风场分析离线完成，不调用付费大模型，不含人工标注。

## 大规模部署与样本外评价

[扩容回测](http://127.0.0.1:8765/lab#scaleup) · [实验报告](studio/extension/REPORT.md) · [模型依据与复现](studio/EXTENSION.md) · [上下界](studio/extension/bounds.csv) · [完整 MILP](studio/extension/milp.csv) · [逐风暴比较](studio/extension/comparison.csv) · [整场重抽样](studio/extension/storm_blocks.csv)

![实验中心的扩容回测，比较四架机在相同留出风下的航线](docs/images/expansion.png)

**强化定价下界。** 在原双机模型的 25 组实例上保持可行上界不变。风险权重为 0.5 时，平均相对间隙缩小 11.35 个百分点，100 目标从 37.20% 降到 28.32%。再独立搜索 360 轮可降至 27.81%，见[定价轮数对照](studio/extension/iterations.csv)。报告区分有限搜索、10 目标精确解及完整航段 MILP 限时对照。

**候选基地与机队。** 用统一局部搜索比较 3/2、6/2、6/3、8/3、8/4 五种配置。最多 70 个不同驻机组合。地图显示每个留出小时的两套航线，支持切换风暴、回看路线和导出成对方案。候选点仅作仿真。

**风险检验。** 在原来的两场留出风暴之外，增加五场 2026 年训练外风暴，另对十目标实例进行 2022–2026 年逐年验证。37 个不同风暴编号包括 2026 年的五场。风险规避会改变部分驻机选择，尾部损失有升有降。整场重抽样显示比较方向受风暴选择影响。

完整复现需 C++17 和 [扩展依赖](studio/extra-requirements.txt)。安装后用 `python3 -B studio/replicate_extension.py --audit-only` 核验，或用 `python3 -B studio/replicate_extension.py studio/runs/full` 在新目录重跑。本轮计算不调用付费大模型。

## 实验中心

启动后打开 [本机实验中心](http://127.0.0.1:8765/lab)，按布点种子、目标规模和评价风组比较部署。点击每个情景的柱形查看对应航线。右侧切换风险偏好，选择「重新求解当前部署问题」可从本机启动双进程 LBBD，保存新的路线、割及上下界。默认使用本地澳门矢量底图和已归档的双轮诊断，不需要密钥。进入「求解验证」点击「核验本地归档」，可下载带 SHA-256 的校验摘要。

![本地矢量底图与风险策略配对](docs/images/lab.png)

[实验协议及公式说明](studio/EXPERIMENTS.md) · [计算结果摘要](studio/results/REPORT.md) · [50 个策略](studio/results/policies.csv) · [63 次小例计时](studio/results/timing.csv) · [18 次规模计时](studio/results/paired_scale.csv) · [可重算路线](studio/results/training.json)

| 功能 | 本次归档的覆盖范围 |
| --- | --- |
| 证据诊断 | 65 个事件窗口，1,402 个片段，766 条不同原文。两轮判断有 171 条分歧。可搜索原文并回到官方来源。 |
| 事件回放 | 12 个窗口形成条件任务，合计 26 个事件内去重地点。10 个全路线 LBBD 在容差内最优，1 个达到时限后用独立定价核对，1 个不可行。 |
| 首版规模与风险 | 从真实路口构造 5 个种子的 10、20、30、50、100 目标实例。30 个训练风，50 条留出小时风。25 组中 3 组改变驻机，留出尾部损失一降两升。 |
| 求解验证 | 完整路线 MILP、单进程和双进程 LBBD、航段 MILP、分支定价、独立动态规划与消融。大规模采用受限搜索，只报告可行方案及有效界。 |

**解释范围**　这是固定时点的历史条件仿真。路口压力测试未把抽样点认定为真实水浸地点。没有人工参考集，不能以双轮一致率代替准确率。候选基地、机型和设备参数均为理想化设定，结果不用于实飞。

<details><summary>查看求解器验证和手机界面</summary>

![计时与证书](docs/images/performance.png)

<img src="docs/images/mobile-lab.png" width="310" alt="手机端配对评价">

</details>

## 地图工作台

「实验设置」中选择「双轮证据归档 · LBBD」与卡努 2017-08，核对地标路段的原文、代理坐标和到达时刻。山竹 2018-06 涉及停车场与内港区域，马鞍 2022-04 包含当前电池条件下不可达的路环任务。原有「通报道路」「通报道路与区域代理」仍保留为 [冻结规则基线](studio/macau/README.md)，与双轮诊断的准入规则不同。

![风迹桌面工作台](docs/images/workspace.png)

工作台首屏四个目标是独立演示布局，不参与历史通报任务统计。实验中心可切换到实际已归档的研究批次。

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

使用以下命令验证当前归档，或在独立目录完整重跑。重跑需安装 C++17 编译器，首次使用请查看 [实验操作手册](studio/EXPERIMENTS.md)。以下命令不会重复发起付费诊断。

```bash
python -B studio/verify_lab.py
python -B studio/reproduce.py studio/runs/replication-01 --full
python -B studio/release.py WindTrace.zip
```

### 旧版独立演示与规则基线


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

- **通报筛查**。65 个窗口中 56 个命中水浸关键词，共 1,402 个片段。按界面每窗最多 6 句筛查，3 个窗口得到实况地名。用同一套 R 规则扫描全部命中句后，5 个窗口得到实况地名，仍无记录通过旧版三处地理登记与事件关联筛选。CSV 的 `observed_place_strings` 统计前六句中不同地名数，`all_segments_with_place` 统计全量中含实况地名的句数。两者都不代表经核验的任务数。零命中不能推出没有灾情。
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

以下说明适用于原地图工作台和命令行，科研地图另见[地图计费](studio/MAP.md)。原工作台「检查连接」只查询模型目录。S/M 会发送最多 6 条公开片段，每条最多 420 个字符，外加编号和提示词。每次请求的输出上限为 1,400 tokens。重新运行 S/M 可能重复计费，前一次请求成功后即使后续解析失败也可能产生费用。网页会先确认，命令行须显式提供 `--paid`。没有累计金额硬限额。导出 JSON 的 `usage` 只覆盖成功返回并保留的运行，实际消费以[平台账单](https://platform.deepseek.com/)和[官方价格](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)为准。切换已有风情景、回放与地图点选重算均不调用模型。

## 数据和模型边界

| 输入或模块 | 本版本的处理 |
| --- | --- |
| [政府通报](corpus/v1/README.md) | 2017–2025 年，65 个影响窗口，2,433 份网页快照，去重后 2,393 条。包含早期 16 条，不能重复相加。5 个沿用开发时点，60 个使用事后目录结束日中午作为探索时点。 |
| [风场与时点](catalog/hourly_wind.csv) | 64 个 IBTrACS 编号，1,625 条逐小时区域 10 米风。排除同风暴、未结束窗口、截止后与留出记录。模型使用可作业风域内的静态情景，未将目标事件后续实况作为输入。 |
| [地理登记](output/next_stage_campaign_v4_20261009/data/geography_registry.json) | 原演示有 3 个设施代理位置。新增[地名索引](studio/macau/source.json)覆盖道路、设施与地名，供独立的通报模式与搜索使用。区域性表述不能唯一确定现场坐标，未建立完整的历史必检清单。 |
| [网页求解器](studio/engine.py) | 固定两架同型机、三个假设基地，枚举 6 种驻机组合，按情景枚举访问顺序、两机任务分配与架次切分。使用有限组合上的点割与不可行排除割。任务增加后枚举量快速上升。 |
| [论文模型](manuscript/sections/04_mathematical_model.tex)与[完整 LBBD 推导](manuscript/sections/05_lbbd_algorithm.tex) | 网页另有[固定基地数 LBBD 求解器](studio/paper_solver.py)，使用完整路线的小规模特例，详见[数值假设](studio/README.md)。[旧版开发实验](output/next_stage_campaign_v4_20261009/执行报告.md)另有 9 架机、4 个抽象基地的条件实验，配置不同，不能混用结果。 |

实验中心使用 [分支定价](studio/pricing.py) 和 [并行主问题](studio/large_lbbd.py)。留出评价覆盖两场风暴，仍需在新增事件上确认。尚无人工参考集，不报告语义准确率或实际救灾成效。

[研究框架图](framework.svg) · [七个项目 Skills](.agents/skills) · [历史实验与文稿编译](docs/research.md) · [原始文件溯源](DATA.md) · [风场管道](typhoon_wind_pipeline)
