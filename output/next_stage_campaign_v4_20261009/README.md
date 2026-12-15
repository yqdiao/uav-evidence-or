# 最终开发实验包 v4

主报告：[执行报告](执行报告.md)。

- [总体摘要](results/execution_summary.json)
- [方法对照](results/method_comparison.csv)
- [官方通报链接](results/source_links.csv)
- [风覆盖](results/wind_coverage.csv)
- [多基地界](results/multibase_bounds.csv)
- [研究框架](研究框架更新.md)
- [空参考标注模板](annotation/参考标注空模板.csv)

前端运行命令：`OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 src/run_campaign.py`。已有运行会读取结果缓存并核对冻结文件，不重复计费；新版本须先建立新协议和新call ID，不能覆盖旧数据。

本包是开发实验，不含人工语义金标准。点任务子集的数学证书不能证明灾情需求完整性。
