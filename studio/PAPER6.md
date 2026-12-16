# 第四至第六节的计算复核

原有实验使用 [c9aa8fc 的求解器和训练检查点](https://github.com/yqdiao/uav-evidence-or/tree/c9aa8fc)。仅使用历史归档与受控布点。复核不需要大模型密钥、联网推理或人工标注。后台批处理可用的算法与 6 秒对照运行的算法有所不同。

[新增五个布点的长时续算、原始记录与核验步骤](PAPER6_LONG.md)

## 复算方法

在完整仓库或随附实验包的根目录运行。要求 Python 3.13、C++17、NumPy、SciPy 与 highspy。保留 Python 断言，勿使用 -O。已安装依赖时可以跳过安装命令。

~~~bash
python3 -m pip install -r studio/extra-requirements.txt
python3 -B studio/paper6_summary.py studio/paper6
python3 -B studio/fleet_arc.py
python3 -B studio/test_arc_resets.py
~~~

前一条汇总命令复读全部 120 个等时记录，检查实例哈希、时限、界次序、共同起点和每个上界的逐风航线。完整时会重新生成相同的 timing.csv。以下命令在另一个目录重做新增计算。计时前关闭其它高负载任务，固定机器和线程，按顺序运行。保留原目录便于比较，重新计时的秒数和界可能不同。

~~~bash
python3 -B studio/paper6_exact.py studio/runs/repeat6
python3 -B studio/paper6_reach.py studio/runs/repeat6
python3 -B studio/paper6_check.py studio/runs/repeat6
python3 -B studio/paper6_fixed.py studio/runs/repeat6
python3 -B studio/paper6_timing.py --out studio/runs/repeat6
python3 -B studio/paper6_summary.py studio/runs/repeat6
~~~

- [误差](paper6/errors.csv)、[电量](paper6/stress.csv)、[不可达](paper6/reach.csv)和[八点固定基地](paper6/fixed.csv)使用五个新增种子 3109、4253、5521、6827、7919，见 [矩阵](paper6/dp.npz)。矩阵行依 [部署顺序](paper6/layouts.json)，列依训练或留出风顺序。矩阵内大于等于 1e25 的值表示不可行。单架次对照只允许在空访问集出发，代码在临时目录编译。布点与风的不同种子用途见第六节。
- [交叉核验](paper6/crosscheck.csv)的每行包含独立的机队组合最优值、显式列分支定价、限额分支定价及共享割相对 24 个部署参考值的最大超额。单机标签共用，48 个三点子问题另用排列穷举。脚本还检查四角个体可达但联合不可行的反例。
- [规模组](paper6/large_fixed.csv)按原五个种子重新筛选驻机行并优化主问题。p 为 0 表示开启数内生。layout、wind 和 JSON 驻地均从 0 开始，正文和 home 文本列从 1 开始。两类机体按 A、A、B 排列。先写 freeze.csv 和 large_freeze.csv 再读取 125 小时留出风，八点重排用动态规划，大例重排用相同的可行路线算法。大例沿用已保存的逐情景界，未宣称逐部署精确最优。
- [计时](paper6/timing.csv)的 full 是限时程序，point 禁用共享割，plain 简化定价，milp 为完整弧模型。warm 和 mipstart 共享初始驻机与逐风调度。每格预算 6 秒，4 个进程或线程。end 是已接受结果的记录时间，wall 包含退出清理。START 表示只保留起点，TIMEOUT 表示未及时返回证书，空上界不表示不可行。原始 JSON 按方法、种子和目标数命名。负目标编号表示新架次首点。计时口径不含资料准备。首次运行部分时段同机另有离线核算，每格一次，不能作总体显著性推断。
- [原五种子长时续算](advances/bounds.csv)及[标签消融](advances/pricing_pairs.csv)来自已核验的归档。见 [算法复核](ADVANCES.md)、[原始并行阶段](PARALLEL.md)和[小例实验](EXPERIMENTS.md)。原五种子没有独立于开发。与新种子的等时实验分别解读。

## 正文与代码

| 推导 | 实现 |
|---|---|
| 逐机航时、续航、容量和驻机对称性 | mixed_study.py，mixed_master.py |
| 全情景弧模型、初解编码和逐航段复核 | fleet_arc.py，fleet_warm.py，exact_price.py |
| 结构覆盖、LP 对偶、点割、邻域割 | paper_solver.py，output/experiment_campaign_20261007/src/structural_cuts.py |
| 并行分解、选行主问题、跨驻地割 | large_lbbd.py，parallel_fleet.py，mixed_master.py，dual_fleet.py |
| 显式列与限额分支定价 | duty_dp.cpp，duty_columns.cpp，exact_price.py，branch_fleet.py |
| 后缀界、标签支配、乘子稳定化 | labels.cpp，stabilized.cpp，boost.py |
| 路线迁移、机队交换、阈值列组合 | transfer.py，exchange.cpp，improve.cpp，join_price.py，join.cpp |
| 限时对照 | race_lbbd.py，fleet_warm.py，paper6_timing.py |
