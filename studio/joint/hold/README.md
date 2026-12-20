# 15 秒预算下的独立布点复验

[汇总结果](RESULTS.md) · [终点索引](proof_index.jsonl) · [分项删除](DELETION.md) · [地图试算](https://yqdiao.github.io/uav-evidence-or/?strategy=reserve&budget=15&n=100&seed=754203593&design=random&view=split)

本次验证针对新建部署的派发节奏。三种策略为 `joint`、`staticJ` 和 `reserve`。评价节奏调整时配对比较同一布局、同一重复的 `reserve` 与 `joint`。第三组提供固定策略参照。该试验是在主试验后设计的独立布点复验。两轮均使用相同的 30 个训练风情景，所以结果不能说明新风暴下的表现。

对 `joint-check:0` 至 `joint-check:3` 分别取 SHA-256 摘要的前 31 位，按大端无符号整数解释，得到 754203593、2145324227、718445420、1600516118。每个种子生成一组随机和一组聚集布局，每组 100 个目标。程序检查种子与完整点集未在历史布局中使用。不同布局可以共享部分路口。

每个布局的三种策略各重复三次，合计 72 次独立启动，分 9 批在 8 个虚拟 CPU 上执行。同一布局和重复使用同一个核，三种策略轮换执行顺序。不同重复更换核。该设置不能排除宿主机负载影响。比较时先在相同布局内汇总重复，跨种子汇总需保留同一种子两种布局的配对关系。

在当前目录执行下列命令可检查与父目录脚本的一致性并重建输入。生成的文件已存在时，脚本会检查内容一致。需要 Python、NumPy、父项目的实例生成依赖及 Node.js。

```sh
python3 -B generate.py --check
python3 -B layouts.py
python3 -B rebuild_inputs.py
node start.cjs
python3 -B audit.py --inputs-only --screen
```

正式运行使用父目录的求解内核和 `reserve.js`，按主试验的镜像、计时口径和证书格式工作。共同解预生成在预算外，实例初始化与共同解复核计入求解时间。首解时间记录首个已验证方案的发布时刻。终点回调后单独压缩证书，压缩耗时不计入回调。使用新的输出目录即可独立重跑。

```sh
export JOINT_CHECK_DIR=../../../../tmp/joint-check
bash batch.sh
python3 -B audit.py "$JOINT_CHECK_DIR/log" --screen --evidence "$JOINT_CHECK_DIR/evidence"
```

审计器复算初始下界、初始及终点路线和风险值，核对虚拟 CPU 编号、检查点、间隙积分和证书事件数。定价产生的终点下界须再由父项目的证书回放器逐项重建。
