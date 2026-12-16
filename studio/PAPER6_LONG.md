# 新增布点的完整搜索与界复核

[论文第六节](../manuscript/sections/06_experiments.tex) · [按规模汇总](paper6_long/means.csv) · [逐例结果](paper6_long/bounds.csv) · [各轮更新](paper6_long/stages.csv) · [最终部署与逐风路线](paper6_long/policies.json) · [其他实验](PAPER6.md)

## 问题与比较口径

检验在求解器开发过程中未使用的布点上，原搜索配置能够给出多紧的最优性界。种子 3109、4253、5521、6827、7919 分别从同一澳门道路候选池无放回抽点，取前 20、30、50、100 个目标。各规模共享同一种子的前缀。开发组为 42、1729、2026、73、911，见[原结果](advances/bounds.csv)。布点变化不构成跨城市或独立风暴验证。

每个实例共有 4 处候选基地，容量按顺序为 1、2、1、2。两架 A 型和一架 B 型共 24 种互异驻机方案，均使用相同的 30 个训练风情景。风险目标为期望损失加 0.5 倍 90% CVaR。未使用留出风、人工标注或付费模型。

[批处理程序](paper6_long.py)逐例重建与[限时竞赛](paper6/timing.csv)一致的输入，核对 SHA-256 后从头运行完整程序。旧的 6 秒记录只用于核对实例和比较间隙，没有把短时运行的割、路线或耗时带进长时计算。每例先完成并行情景分解与三轮强化，再从 lift 结束时的主问题继续。求解入口、预算和停止规则与原开发组的 [full 入口](test_advanced.py)相同。各组的耗时随难度变化。

|阶段或资源|20|30|50|100|
|---|---:|---:|---:|---:|
|首次部署批次|24|24|24|24|
|polish 和 price 各自的部署数|6|6|6|6|
|generate 部署数|8|8|4|4|
|lift 部署数|14|10|7|5|
|boost 部署数|18|14|8|5|
|boost 乘子迭代上限|40|20|8|3|
|boost 单次标签上限|20000|6500|2200|650|
|join 部署数|8|9|0|0|
|move、transfer、shuffle 部署批次合计|33|33|33|33|
|focus 部署数|0|8|7|6|

后三项路线搜索依次运行 5、6 和 22 批。30 目标可追加 exhaust，50 和 100 目标可追加 active 和 tail。100 目标若仍有未达标部署，按条件触发 close、last、repair 和 ray。参见[规则与预算](advanced_master.py)和[下界推导](../manuscript/sections/05_lbbd_algorithm.tex)。阶段记录中没有某个自适应步骤，表示没有触发该步。限额内未完成的组合枚举不能增加下界。

## 枚举限额修正

新增种子 7919 的 20 目标首轮搜索遇到新可行路线低于已有下界，主问题一致性检查终止了该轮计算。排查发现旧版 join.cpp 在非 frontier 分支中可能跳过单机列池完整性判断，导致某些超限任务返回完成标志。修订版在两个分支共享的入口拦截未完成搜索，并在 Python 接口与归档复核中再次检查访问数。首轮输出全部作废，发布版本从头计算新增的 20 例。没有调高间隙容差或截断负间隙。对原五种子的归档重放了 12,173 份定价见证和 5,098 次完整组合检查，另有 4,614 次未完成的组合检查均未用于生成下界。开发组结果保持不变。可用以下命令验证限额为 1 时两个分支均不得报告下界，并重放开发组保存的定价见证。

~~~bash
python3 -B studio/test_join.py
python3 -B studio/verify_advances.py --deep --workers 2
~~~

## 核验与复算

在仓库根目录执行。需要 Python 3.13、C++17 和[扩展依赖](extra-requirements.txt)。保留 Python 断言。第一组读取归档，第二组独立重算定价见证，第三组在空目录重跑整套实验。

~~~bash
python3 -m pip install -r studio/extra-requirements.txt
python3 -B verify.py
python3 -B studio/paper6_long_report.py --check

python3 -B studio/paper6_long_deep.py --workers 2

export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
python3 -B studio/paper6_long.py --workers 7 --out studio/runs/repeat-long
python3 -B studio/paper6_long_report.py --out studio/runs/repeat-long
python3 -B studio/paper6_long_deep.py --workers 2 --out studio/runs/repeat-long
~~~

批处理和深度核验都接受 `--sizes 20 --seeds 3109` 做单例复算。每例完整写入后原子改名。重启时跳过已有的同输入、同配置归档，未写完的实例从头计算。汇总程序加 `--partial` 可在运行中只读检查已完成实例。无该选项时，缺一例就停止，不输出完整统计。重新运行的计时、文件哈希及浮点细节可能随平台改变。`--check` 用于原归档与原汇总之间的逐字节比对。

## 字段与审计范围

- [原始日志](paper6_long/)中每个 long_种子_目标数.json.gz 包含输入、情景概率、部署顺序、原始批次、共享割、可行路线、定价乘子及下界、分支与组合搜索记录、计算时间和最终主问题值。解压为 UTF-8 JSON 即可检查。
- bounds.csv 的 gap6 来自限时 LBBD，base_gap 对应 24 种部署首轮完成，lift_gap 是完整程序中进一步强化前的检查点。lb、ub、gap、mean、cvar 和 home 对应完整程序结束时的界与可行策略。home 按 A、A、B 给出从 1 开始的基地号。sha 是实例哈希，archive_sha256 是压缩文件哈希。
- 全部 gap 字段按 (UB − LB) / UB 保存，乘 100 得百分数。先逐例计算再取算术平均。means.csv 的 development 为原五种子，gap 为新增五种子，pooled 仅作十种子描述，below 按未舍入值严格小于 5% 或 10% 计数。绝对上下界差不超过 1e-6 才记为 OPTIMAL_TOL。该状态不同于所设的百分比目标。
- seconds 是调用完整求解入口的墙钟秒数，含进程池首次使用及按需编译开销，不含输入重建、压缩归档和事后复核。各阶段单独计时，不包括所有调度开销。部分时段同机还有对照和核验进程。不能用该秒数与 4 线程 6 秒试验计算加速比。
- stages.csv 按实际执行顺序记录主问题全局界。blocks 以一项部署的 30 个风为一批，best 是从 0 开始的部署行号。policies.json 的 home_zero_based 为从 0 开始的基地号，plans 按风和机体排列，目标从 1 开始，负号表示新架次的首点。losses 可直接用于独立重算风险。
- [汇总程序](paper6_long_report.py)重放所有部署、情景和更新，核对各轮界、可行路线、对偶与分支记录、显式整数主问题及最终风险值。[深度核验](paper6_long_deep.py)复算共享割、时间定价、保存的乘子见证和完整的阈值组合检验。它与求解器共享部分底层程序，不提供独立的完整弧 MILP 全局最优证明。

## 主实验之外的追加搜索

在各规模的同深度结果分别冻结后，对间隙仍不低于相应 5% 或 10% 门槛的实例增加搜索。选择条件依据主实验结果，这组只用于诊断残余间隙。主表始终保留同深度值。每轮选择全局下界对应的一项驻机，处理其全部 30 个训练风。低于门槛、再次选到已处理的部署或完成六批时停止。每个子问题从已保存的非分支定价见证中选下界最高者。

20、30 和 50 目标在原单机界之上分别尝试 12%、9%、7%，8.5%、6.7%、5.4% 和 3.8%、2.5%、1.5% 的阈值增幅，以可行上界为上限。三组每机分别最多搜索 60 万、60 万和 30 万个标签，每次组合上限为 1,800 万对。100 目标固定乘子重算，每机最多 60 万个标签。未完成枚举不生成新下界。额外时间仅统计附加并行搜索调用，未含旧档重读、主问题重放和事后核验。

[单独汇总](paper6_long/supplement.csv)记录追加前后间隙、界、批次数和秒数。每个 extra_种子_目标数.json.gz 按 parent_sha256 绑定同深度归档。下列第一条命令只重放已保存的附加批次，第二条重新执行每一项追加搜索并核对完整记录。若从头复算，在生成自己的长时归档后运行最后一行。

~~~bash
python3 -B studio/paper6_extra.py --summary
python3 -B studio/paper6_extra.py --check
python3 -B studio/paper6_extra.py --out studio/runs/repeat-long
~~~
