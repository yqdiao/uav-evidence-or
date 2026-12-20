# 百目标部署的联合下界与预算调度

[试算地图](https://yqdiao.github.io/uav-evidence-or/?strategy=joint&n=100&design=random&seed=1107244190&budget=60&view=split) · [交互报告](https://yqdiao.github.io/uav-evidence-or/map/joint-results.html) · [主试验](RESULTS.md) · [逐种子留出](POLICY.md) · [终点下界的来源](DELETION.md) · [15 秒复验](hold/RESULTS.md) · [论文](../../manuscript/main.pdf)

在可用时间很短时，继续寻找更好的驻机方案和证明某批竞争方案不可能更好，会争用同一份计算时间。主试验在同一布局、同一初始部署和全部三十个初始情景计划下比较这两类工作如何分配。由数值程序产生和核验界值，不调用付费模型。

## 搜索如何工作

1. 以每个部署的期望损失加 0.5 倍 CVaR₀.₉ 作为风险值。按各部署自己的下界向量排序，取最坏 10% 的概率质量，必要时拆分边界情景。逐情景提升有效下界后重算风险，对所有通过覆盖筛选的部署取最小值。可行上界需要同一部署有全部情景的可行航线。
2. [广播界](bound.md)在相同风情景复用目标势与生成树。每个接收方案按自己的各机驻地、机型、能否直飞往返重新计算端点费用。每架飞机的架次数分成 0、1、2 和至少 3 四类，保留一、两架次时的累计续航上限。运行成本下界与到达次序估计分开计算。对同一项成本的几种下界只取最大值。不同风情景的路线迁移后重新核验。
3. [整机选列](../../docs/map/joint_solver.js)在每个访问目标的时间约束中采用覆盖列的总飞行时间，强于只计该点最短往返。限制主问题使用 HiGHS。对三点和五点集合 S，列的系数是覆盖 S 中目标数的一半向下取整，右端取 |S| 的一半向下取整。[分离程序](strength.js)用分数列提出候选，再检查整组列的违反量，每轮至多增加三条五点行。没有违反时不会添加。
4. 限制主问题的最优值不能直接当原问题下界。恢复对偶界时，将覆盖列飞行时间项放松回单点往返，五点集合只保留对偶常数。对每架飞机在完整列域上求保守的定价下界，限额搜索保留未展开标签的估计。可用时与邻域路径松弛下界取大。分支以目标是否分给指定机体分成两个互补子节点，继承父界。分支下界只在当前情景与部署生效。
5. [预算调度](adaptive.js)结合剩余时间、尾部权重、竞争部署数、近期单位时间收益和连续停滞次数。常规定价为 4 到 32 轮，分支任务选 1、2 或 4 个节点，百目标单机每轮标签上限对应 650、1600 或 2600。局部精算的候选宽度为 8、16、32、64，估计覆盖一半累计不足量所需的部署数，保留下界最弱的一批并轮换其余接收者。这项限制不截断全局有效的定价割。

## 实验与解释

|代码|设置|
|---|---|
|deficit|按[上一轮](../deficit/)的累计不足量分配资源，使用相同的本轮记录器重跑|
|staticJ|有强化结构界、选列松弛与全量广播，常规定价 12 轮，每任务 2 个节点，局部最弱 16 个接收部署。沿用基线的动态角色分配|
|joint|使用同类强化松弛，按预算调整定价份额、广播调用、深度、局部宽度、探索新部署的节奏|
|reserve|仅用于另四个种子的 15 秒复验。第一次成对搜索后将下一对部署的最小派发间隔从 54 调至 84|

主试验取字符串 `joint-v1:0` 至 `joint-v1:3` 的 SHA-256 前 31 位，生成 1107244190、1374428375、1623255728、1855207590。每个种子各生成一组随机和聚集布局。按澳门半岛、氹仔、路氹城和路环 40、25、15、20 个目标抽样，允许不同布局共享部分路口。点位用于受控模拟，不表示均有现场灾情证据。12 个候选基地容量各一，A、B 型各两架，驻地互异，机型内编号可互换。机速分别为 15、18 m/s，单架次续航为 14.4 和 9.6 分钟。2,970 个候选部署先查单点往返可达性。四区共用原有三十个风情景和权重。这一轮验证的是独立布点下的表现，未测试新风暴。

三个预算分别独立启动，8 布局 × 3 策略 × 3 预算 × 3 次重复为 216 次。每次包括一个协调器与三个工作线程，共享 Docker 内一个虚拟 CPU。每批八个容器分用 0 至 7 号虚拟 CPU，同一配对固定核，跨重复轮换运行顺序和核。容器禁网，程序与输入只读，单独挂载凭证输出目录。验证进程可在另两个虚拟 CPU 上运行。宿主机共享缓存、频率、物理核心和内存带宽，不能据此推断物理隔离下的并行加速比。

共同初始方案由 `start.cjs` 预生成。计时从启动协调器开始，包含筛选、初始航线验证、内核加载和搜索，不含容器启动、初始解生成和返回后的凭证压缩。首解指首次发布已核验的共同部署。终点时限按回调时刻判断。PDI 对已发布的相对间隙作分段常数积分，首解前取 1，最后一项延至预算截止。进程 CPU 时间采样与墙钟时限分别报告。

比较时按布局等权。相同种子下的两种布局一起留出。通过重新搜索比较三套完整配置，无法把差别单独归于某一条不等式。删除法固定已经发生的搜索轨迹。用三次不同策略的最佳上下界拼成的 envelope.csv 需要约三倍预算，只用于诊断。15 秒复验由主试验的短时结果触发，使用[全新布局](hold/)并单独汇报。

## 机制检查

[构造例](lp_witness.cjs)只验证约束与求解器接口。两目标试验中，四架飞机各承担四分之一列把原 LP 目标压至 0.26，强化后为 0.68。三边形与五边形试验分别由 0.0925 和 0.1075 升至 0.205 和 0.22。三组结果与穷举 4、33 和 40 个整数方案的最优值相符。这些人工系数不用于评估澳门案例。正式运行是否触发分离见各行 lpCuts 和 quintRows。

## 复核归档

从仓库根目录运行。需要 Python 3、NumPy、Node.js 22 和足够内存。终点重建需要重新执行定价，时间显著长于日志一致性检查。

```sh
python3 -B verify.py
cd studio/joint
shasum -a 256 -c inputs.sha256
(cd hold && shasum -a 256 -c inputs.sha256)
python3 -B rebuild_inputs.py
python3 -B hold/rebuild_inputs.py
python3 -B hold/generate.py --check
python3 -B audit.py records.jsonl.gz --screen --evidence evidence
python3 -B hold/audit.py hold/records.jsonl.gz --screen --evidence hold/evidence
node bounds.cjs
node tree_tests.cjs
node check_lp.cjs
node lp_witness.cjs
python3 -B validate_report.py
node ../check_replay.cjs
node proof.cjs . 0 15 joint-15-1-0
python3 -B replay.py --jobs 4
python3 -B replay.py --hold --jobs 4
```

- [输入清单](inputs.sha256)与[仓库清单](../../SHA256SUMS)覆盖发布文件。每条归档按策略、秒数、重复编号和从零起算的布局编号检索。一个压缩事件文件对应一次独立运行。`t` 存树的起点、迭代上限、接收行和广播标志，`s` 存投影规模、选择序号和目标部署，`p` 存完整的定价乘子，`b` 存分支、逐轮乘子、集合行、标签限额和邻域选项。
- [日志复核](audit.py)重算初筛和两端可行路线，检查飞行时长、电池、覆盖、迟到、风险、核绑定、发布轨迹及积分。记录中的“未独立验证搜索 LB”只描述这一脚本。另用 [proof.cjs](proof.cjs) 和 [proof_tree.cjs](proof_tree.cjs) 复算每个适用部署的下界，独立重建活动队列和关闭叶的最弱界。回放使用相同的矩阵计算、初筛 JS 和 WASM 数值内核，初筛另有独立 Python 实现。终点 LB 的核对容差为 10⁻⁸，终点 UB 为 10⁻⁷。
- [回放索引](proof_index.jsonl)保存压缩文件哈希、重建的最低行、节点数、终点差值和分项删除结果。它不保证每轮定价穷尽所有路径、分支树遍历完毕，也不重建中间时点的全部路线。该索引对应这里的归档。在线试算自建起点，可修改基地限制和风险偏好，不能拿归档证书认证另一轮结果。

## 重跑与生成报告

```sh
# 在 studio/joint 目录执行。重跑时建议使用新的空目录。
export JOINT_DIR="$(mktemp -d)"
export JOINT_CHECK_DIR="$(mktemp -d)"
bash batch.sh
bash hold/batch.sh
python3 -B audit.py "$JOINT_DIR/log" --screen --evidence "$JOINT_DIR/evidence"
python3 -B hold/audit.py "$JOINT_CHECK_DIR/log" --screen --evidence "$JOINT_CHECK_DIR/evidence"
python3 -B report.py "$JOINT_DIR" --preview "$JOINT_DIR"
python3 -B report.py "$JOINT_CHECK_DIR" --hold --preview "$JOINT_CHECK_DIR"
python3 -B selection.py "$JOINT_DIR"
python3 -B replay.py --archive "$JOINT_DIR" --publish --jobs 4
python3 -B replay.py --archive "$JOINT_CHECK_DIR" --hold --publish --jobs 4
python3 -B attribution.py "$JOINT_DIR"
python3 -B attribution.py "$JOINT_CHECK_DIR"
```

使用镜像摘要固定的 Node 22 Alpine 和至少八个虚拟 CPU。异步任务的返回顺序与耗时允许变化，重跑不要求产生逐字节相同的轨迹。报告预览的地图链接指向已发布布局，切勿把本机新结果与已发布的线上回放混用。如需从源文件再生成求解器，在独立工作副本中用 `python3 -B generate.py` 和 `python3 -B reserve.py`，用 Zig 0.13 执行 `ZIG=/path/to/zig sh build.sh`。生成的内核需与地图的 `joint.wasm` 核对。布局可由 `layouts.py` 再生成，起点脚本依赖原始地图内核。前端只展示二维模型算出的航线，三维建筑没有参与避障或绕流计算。

## 地图求解记录

[联合自适应](https://yqdiao.github.io/uav-evidence-or/?strategy=joint&n=100&design=random&seed=1107244190&budget=120&view=split) · [联合固定](https://yqdiao.github.io/uav-evidence-or/?strategy=staticJ&n=100&design=random&seed=1107244190&budget=60&view=split) · [15 秒预留调度](https://yqdiao.github.io/uav-evidence-or/?strategy=reserve&n=100&design=random&seed=754203593&budget=15&view=split)

选择百目标布局，按需锁定基地和风险权重，等待结果后下载搜索记录。此处使用浏览器实时求解，运行时负载、起始解和可用部署可能与主试验不同。短时模式对每轮求解限制为 15 秒。只有从上述三种联合策略下载且含有 pricingProof 的新记录可重建终点下界。旧策略可用第一条命令复核上界。

```sh
# 从仓库根目录运行，替换为实际下载的文件名
node studio/check_certificate.cjs path/to/lbbd-export.json
node studio/joint/live.cjs path/to/lbbd-export.json
```

可用 `node studio/joint/live_test.cjs reserve 15 0.5` 检查从启动数值工作线程到导出与复核的过程。该检查不参加主实验。

第一条命令单独重建飞行与风险上界，并核对历史记录的一致性。第二条在此基础上复算定价与分支树的数值下界，可能需要额外时间。工作线程只接受本轮截止前返回的求解结果。定价记录保存在下载文件中，无需上传路线或配置密钥。程序验证相同的公开布局、风情景、风险权重和基地限制下的终点界，不能认证日志中的墙钟时间，也不能把局部基地条件下的界当成任意基地组合的界。地图允许提前停止，无可行路线时无法提供完整证书。
