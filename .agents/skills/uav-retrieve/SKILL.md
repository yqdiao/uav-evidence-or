---
name: uav-retrieve
description: 检索澳门归档通报。用于风迹研究台 uav-evidence-or 的固定截止时点仿真。
---
在仓库根目录运行 `python3 -B studio/cli.py 2023-01 --field event`，将示例编号换成指定事件。默认不联网。
在 corpus/v1/documents.csv 中以 event_id、canonical_id 等于 doc_id、pre_T0_candidate 筛查。对照 engine.retrieve 的句号索引和 SHA，分别报告文章数与命中句数。
将缺测、待核与已确认事实分开。不要打印本地密钥或自动重试付费请求。
