---
name: uav-wind
description: 构建成对训练风情景。用于风迹研究台 uav-evidence-or 的固定截止时点仿真。
---
在仓库根目录运行 `python3 -B studio/cli.py 2023-01 --field winds`，将示例编号换成指定事件。默认不联网。
检查每条 source 的时间与风暴编号，排除同风暴及留出资料，核对概率和与风域。用 --field stats 检查域外样本量。
将缺测、待核与已确认事实分开。不要打印本地密钥或自动重试付费请求。
