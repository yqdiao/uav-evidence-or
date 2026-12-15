---
name: uav-diagnose
description: 诊断通报证据冲突。用于风迹研究台 uav-evidence-or 的固定截止时点仿真。
---
在仓库根目录运行 `python3 -B studio/cli.py 2023-01 --field records`，将示例编号换成指定事件。默认不联网。
对照状态、引用和匹配依据，逐条列出支持、冲突或不足。获得付费授权后可加 --mode M --paid 运行双角色核验一次，遇错停止。
将缺测、待核与已确认事实分开。不要打印本地密钥或自动重试付费请求。
