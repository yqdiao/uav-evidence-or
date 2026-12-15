---
name: uav-optimize
description: 核对两阶段巡检部署。用于风迹研究台 uav-evidence-or 的固定截止时点仿真。
---
在仓库根目录运行 `python3 -B studio/cli.py 2023-01 --field result`，将示例编号换成指定事件。默认不联网。
先检查是否存在训练风和可行组合，再检查 trace 上下界、各架次返航电量、到达迟到与尾部风险。运行 python3 -B studio/test_engine.py 复核有限算例。
将缺测、待核与已确认事实分开。不要打印本地密钥或自动重试付费请求。
