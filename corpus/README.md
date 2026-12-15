# 澳门政府台风通报扩展语料

[年度汇总](v1/summary.csv) · [主题统计](v1/topics.csv) · [按事件浏览原文](v1/README.md) · [所有版本](v1/documents.csv) · [覆盖统计](v1/events.csv) · [未匹配窗口](v1/unmatched.csv) · [重复版本](v1/duplicates.csv) · [风场关联](v1/wind_join.csv)

本批是历史回放的候选资料。早期开发集保留在 [原 16 篇目录](../catalog/REPORTS.md)。新增文章没有参与原开发实验，也没有进行人工标注。不得把事件匹配或关键词标签当作已发生水浸的人工判断。

## 事件和时间

- 起点为 [65 个信号窗口](../typhoon_wind_pipeline/data/macau_wind_signal_catalog.csv)。保留原目录中英文名，繁体由 OpenCC 转换。无定名事件保留 UNNAMED。通过 catalog_event_id 对应 IBTrACS storm_id，同时匹配 25 个逐小时风样本。2018-02 与 2018-03 共用风暴编号，不能仅按 storm_id 合并。
- 沿用韦帕（2019）、苏拉、小犬、摩羯及桦加沙原开发时点。其他 60 个窗口暂以目录结束日澳门时间 12 时为探索性分界。结束日来自事后整理，不能据此声称实现了实时决策。正式回放须另行预先指定当时可观察的决策触发条件。
- pre_T0_candidate 为公布时刻在闭区间 [T0−96h,T0] 内的候选，post_T0 仅允许事后评价。older_than_96h 为更早记录。原苏拉补抓与日级时间分别标记 recovered_only 和 day_precision_review。所有时点均按 UTC+8 处理，风表为 UTC。按发布时间筛选无法保证历史网页未被修订。
- [逐小时表](../catalog/hourly_wind.csv) 与 [NetCDF 溯源](../catalog/wind_lineage.csv) 用事件窗口、风暴编号和 UTC 时刻连接。wind_join.csv 给出含表头的 CSV 行号与去重记录 ID。关联气象数据供追溯，训练时应排除目标事件和截止后观测。

## 检索与筛选

[门户检索日志](v1/discovery.csv)记录目录和关键词页的 URL、检索时刻、哈希及条数。[详情日志](v1/retrieval.csv)记录详情页筛选结果。2018 年起使用澳门政府繁体门户公开新闻分页，按页面标示的实际日期插值查找，并选取信号开始前一日至结束后两日的窗口。关键词包括热带气旋、风球、暴雨、水浸、民防、防风、停驶和复航等。另以繁体名称检索站内首屏，补查 2025 年 11 月。门户分页受置顶、重复内容和检索日期影响，可能遗漏未提及天气的设施通告。

2017 年使用澳门新闻局公开详情页，搜索词和候选 URL 见 [queries.json](queries.json)。门户中由气象局、民防、交通事务局和市政部门等发布的原文按来源栏登记。检索不是各机构独立站点的全量镜像。未命中仅表示本次未取得匹配材料。每个 HTML 为对应抓取时刻的网页字节，不包含外部图片和脚本依赖。各页面归属原发布方，链接与时间见 documents.csv。

标题命名优先于正文命名，再按是否落在核心日期区间排序。相邻窗口同分记录记为 ambiguous，未直接分配。仅有日期和天气关键词的记录标为 date_topic_only，需复核。prior_catalog 表示原目录关联。主题 warning、situation、traffic、closure、recovery 可多选，只表示关键词提示。situation 可能包含预报或否定句，不能直接生成必检集合。

去重时先合并相同 URL，在同一事件内用新闻局相同稿号及繁转简、移除标点与空白后的全文哈希聚合转载与语言版本。正文归一化后少于 80 字的短稿还要求标题一致。跨事件的重复模板保留。优先选择较早的版本，补抓记录排在最后。保留各版本独立的原文、发布时间和 SHA-256。文本不同的滚动更新保留。canonical_id 用于计数，不得将后发版本内容提前使用。异稿号的改写转载可能仍有残留。

## 复核与重建

以下命令从仓库根目录运行。离线复核只需标准库。
    
    python3 verify.py
    python3 corpus/check.py

若需逐篇从已归档 HTML 重提标题、机构、时间和正文，可安装下列依赖后运行 `python3 corpus/replay.py`。原 16 篇由根目录的 `python3 replay_raw.py` 复核。

联网重采请使用独立工作副本和新的空缓存目录，先将既有 corpus/v1 移到副本外。以下命令会访问较多公开页面，网站拒绝或限速时应暂停。不要将缓存提交进仓库。

    python3 -m pip install -r corpus/requirements.txt
    python3 corpus/fetch.py ../news-cache
    python3 corpus/late.py ../news-cache
    python3 corpus/gcs.py ../news-cache
    python3 corpus/supplement.py ../news-cache
    python3 corpus/build.py ../news-cache
    python3 corpus/index.py ../news-cache
    python3 corpus/check.py

采集版本以 Git 提交和根目录 SHA256SUMS 为准。分页与网页变化会导致新抓取结果不同。正文为空的图集页、缺少发布机构或存在事件归属歧义的页面单列在 review 目录，未计入正文数量，也未对图片做 OCR。其他排除结果可查详情日志。新旧批次须按来源和哈希比对，不覆写历史开发清单。
