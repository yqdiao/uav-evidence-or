# 论文、历史实验与研究资料
多智能体证据诊断与两阶段无人机巡检研究 · 2026-12-15

[中文稿](../manuscript/main.pdf) · [模型](../manuscript/sections/04_mathematical_model.tex) · [LBBD](../manuscript/sections/05_lbbd_algorithm.tex) · [证据诊断和 TikZ 总图](../manuscript/sections/03_problem_description.tex)

![从通报核验到部署评价](../framework.svg)

[逐篇阅读通报](../catalog/REPORTS.md) · [原始文件与复现方法](../DATA.md) · [逐小时风场溯源](../catalog/wind_lineage.csv)

## 扩展语料与原始开发集

[65 个台风窗口与逐篇正文](../corpus/v1/README.md) · [事件统计](../corpus/v1/events.csv) · [扩展语料的筛选、去重和复现](../corpus/README.md)

扩展版包含下方 16 条开发记录。请勿叠加统计。日期与主题匹配只生成候选，不能作为人工核实的水浸任务。

## 原开发集与历史方向风

[合并通报目录](../catalog/official_reports.csv)汇总五场开发事件的 16 条候选链接。早期 5 条中 4 条下载成功待复核，1 条在实验时下载失败，已于 2026-12-15 补抓并单列。后续 11 条中 10 条符合时间筛选，1 条超出截止时点。历史版本均未独立确认。此目录只涵盖开发资料清单，不代表澳门全部通报。原文链接与本地归档摘要可用于核查。

[逐小时方向风](../catalog/hourly_wind.csv)保留 [ERA5 区域 10 米风处理表](../typhoon_wind_pipeline/data/wind_observations.csv)的全部 1,625 行。气象来向从正北顺时针计度，东西与南北分量分别为负风速乘以来向角的正弦与余弦，向东、向北为正，单位 m/s。根据[事件表](../typhoon_wind_pipeline/data/typhoon_events.csv)匹配登陆时刻（缺失时取最近接近时刻）后第 6 至 30 小时，每段 25 条。2018-02 和 2018-03 在归档中共享风暴编号 2018195N19138，故 65 个窗口对应 64 个编号。50 条归档留出记录已在全表标记，勿重复追加。单事件回放应重新按当时可得性筛选。

运行 `python3 build_catalog.py` 可离线重建两表。[原始数据与复现指南](../DATA.md)提供 88 个 NetCDF、IBTrACS 西太平洋原表的无损压缩包及 16 份通报网页与正文。初始实验目录下的同名原始 CSV 与管道中三份事件和风记录表内容相同。

## 复核顺序

在仓库根目录运行 `python3 verify.py`。只使用标准库，检查归档 SHA-256、通报编号、三个开发事件的风矢量、全部样本赋权与文稿交叉引用。进入 manuscript 后运行 `latexmk -xelatex main.tex` 或 `tectonic main.tex`。PDF 为本地 Tectonic 编译，字体和分页可能与 Overleaf 有差异。在线原稿第四、五节未改动。

## 资料与计算记录

|目录|内容与限制|
|---|---|
|[开发实验 v4](../output/next_stage_campaign_v4_20261009/执行报告.md)|三场历史事件、R/S/M 及消融、时间和费用、多基地条件求解。详见[对照表](../output/next_stage_campaign_v4_20261009/results/method_comparison.csv)和[冻结配置](../output/next_stage_campaign_v4_20261009/frozen_protocol.json)|
|[官方通报目录](../output/next_stage_campaign_v4_20261009/results/source_links.csv)|原始网址、发布时间与历史版本核验标记。页面更新会影响历史可得性。按事件分组，截止后的观测仅用于独立评价|
|[参考标注模板](../output/next_stage_campaign_v4_20261009/annotation/参考标注空模板.csv)|尚无正式人工参考集，不能据此报告真实召回率或诊断收益|
|[Agent 代码](../output/next_stage_campaign_v4_20261009/src)|工具、提示、历史处理与求解接口。[早期试跑](../output/agent_pilot_20261008)及[理想化敏感性分析](../output/idealized_sensitivity_20261009)单列|
|[风场管道](../typhoon_wind_pipeline)|[IBTrACS](https://www.ncei.noaa.gov/products/international-best-track-archive) 与 [ERA5](https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels)。见目录中的 README、配置、依赖、处理后样本和情景。原始资料按提供方条款获取|
|[数值实验](../output/experiment_campaign_20261007)|历史求解器、实例、旧实验汇总和受控误差实验。旧编号及运行假设按对应配置解释，不能直接当作当前稿件的数值结果|

## 本次提出的诊断实验

固定事件、时点、任务规则和地理名录。记录原文及段落、候选事实、同一时段的支持或反证、规则编号、位置来源、修正前后值及待复核原因。预警单独出现时对“已经发生”判为证据不足。退水是否取消任务依照预先登记的检查目的处理。

对照 R 固定规则、S0 直接抽取、S 单智能体核验、M 分工反馈。S0 是新增对照，历史求解器目录中的同名实验不代表该方法。以同一批记录比较发现率、修复率、误改率及复核率。按整场事件留出，分别汇报人工参考与注入错误。固定部署，在共同任务和风情景下重排路线，先报告不可行，再比较期望、CVaR 与遗憾。该协议待正式标注和重跑。

## 复现边界

本仓库保存开发快照及可独立检查的结果。旧脚本依赖原目录、外部数据缓存和相应求解器。个人路径已脱敏，运行旧脚本前需将路径映射至本地副本并另建新运行目录。历史清单中的原机哈希与本次分发清单不同。未包含登录信息、授权密钥、逐次 API 请求缓存、部分含私人标识的追踪记录、第三方报告照片及逐节点求解日志。离线检查不会请求付费服务，也不构成对优化结果或人工标签的独立验证。
