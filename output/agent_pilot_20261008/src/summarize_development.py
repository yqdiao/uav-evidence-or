"""Report all observed development results and limitations without gold-label claims."""
from pathlib import Path
import csv
import hashlib
import json
from pilot_runtime import BASE, OUT, read_rows, write_json, budget_snapshot, priced_usage

rows=json.loads((OUT/'RSM_summary.json').read_text())
faults=json.loads((OUT/'E6_summary.json').read_text())
repairs=json.loads((OUT/'review_repairs/summary.json').read_text())
gates=json.loads((BASE/'results/development_gate_checks.json').read_text())
prior=read_rows(BASE/'results/request_ledger.jsonl')
responses=[r for r in prior if r['event']=='response']
new=[]
for p in sorted((BASE/'results').glob('development*/api_ledger.jsonl')):
    new.extend(r for r in read_rows(p) if r['event']=='response')
responses+=new
total_usage={k:sum(r['usage'].get(k,0) for r in responses) for k in ['prompt_tokens','completion_tokens','total_tokens']}
total_cost=sum(priced_usage(r['usage']) for r in responses)
assert abs(total_cost-budget_snapshot()['conservative_accounted_cny'])<1e-9
assert total_cost<=10
fields=['event_id','method','status','proposed_records','accepted_record_count','mandatory_candidates','llm_calls','tokens','wall_seconds','challenge_count','or_dispatch']
with (OUT/'RSM_metrics.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows({k:r.get(k) for k in fields} for r in rows)

# Preserve original per-run counters; reconcile failures from complete provider logs.
reconciliation=[]
for phase in ['development','development_v2','development_v3']:
    d=BASE/'results'/phase
    if not (d/'api_ledger.jsonl').exists():continue
    replies=[r for r in read_rows(d/'api_ledger.jsonl') if r['event']=='response']
    for result_file in sorted((d/'runs').glob('*/result.json')):
        r=json.loads(result_file.read_text())
        prefix=('' if phase=='development' else phase.replace('development_','')+'_')+r['event_id']+'_'+r['method']+'_'
        used=[x for x in replies if x['call_id'].startswith(prefix)]
        reconciliation.append({'phase':phase,'event_id':r['event_id'],'method':r['method'],'status':r['status'],
            'original_run_counter_calls':r['llm_calls'],'ledger_calls':len(used),
            'original_run_counter_tokens':r['tokens'],'ledger_tokens':sum(x['usage']['total_tokens'] for x in used),
            'failure':r.get('failure')})
write_json(OUT/'all_phase_accounting_reconciliation.json',reconciliation)
summary={'phase':'development_only','human_annotation_available':False,'main_version':'v3',
    'RSM_runs':len(rows),'RSM_output_completed':sum(r['status']=='COMPLETED_INCOMPLETE_INPUT' for r in rows),
    'certified_real_optimization_instances':0,'real_deployment_solver_runs':0,
    'controlled_gate_cases':len(gates),'controlled_gate_passed':sum(r['passed'] for r in gates),
    'controlled_wind_manifest_cases':len(faults),'wind_exact_error_set_matches':sum(r.get('exact_error_set_match',False) for r in faults),
    'targeted_review_replays':len(repairs),'targeted_review_replays_passed':sum(r.get('passed',False) for r in repairs),
    'all_generation_calls_including_initial_probe_and_failed_versions':len(responses),'all_usage':total_usage,
    'conservative_peak_uncached_cost_cny':total_cost,'provider_invoice_cost_cny':None,'authorized_limit_cny':10,
    'formal_accuracy':None,'regret':None,'formal_multiagent_ablation_run':False,'end_to_end_optimization_certificate_run':False}
write_json(OUT/'final_summary.json',summary)
write_json(OUT/'budget_summary.json',budget_snapshot())

lines=['# 澳门 R/S/M 开发联调报告','', '日期：2026-10-08。用户已确认暂时无人标注，本阶段按开发联调执行。', '',
'## 1. 本轮完成情况','',
'- 真实调用 DeepSeek 官方 `deepseek-flash`，运行苏拉 2023、摩羯 2024 两个事件的 R/S/M。',
'- v3 的 6 组输出均完成；输入包含已归档的 4 篇官方通报，以及相同的地点、场地和风数据工具。',
'- S 为提案加自检；M 为报告提案、地理/场地/历史三类复核，再由报告角色修订。协调器是确定性程序。',
'- 两类语言方案具有相同模型、模式、工具权限及资源上限。M 各角色在本次试跑中顺序执行，未测量语言 Agent 并行加速。',
'- 本轮工具数据由协调程序预取；模型在 R/S/M 主运行中未额外主动请求工具。此前接口试跑已验证一次模型主动工具调用闭环。',
'', '## 2. v3 实测结果','',
'| 事件 | 方法 | 提出记录 | 通过字段及原文子串检查 | 巡检候选任务 | LLM 调用 | tokens | 墙钟秒 |',
'|---|---|---:|---:|---:|---:|---:|---:|']
for r in rows:
    name='苏拉' if 'SAOLA' in r['event_id'] else '摩羯'
    lines.append(f"| {name} | {r['method']} | {r['proposed_records']} | {r['accepted_record_count']} | {r['mandatory_candidates']} | {r['llm_calls']} | {r['tokens']:,} | {r['wall_seconds']:.3f} |")
lines += ['', '**表中的记录包含历史关闭、恢复开放、预测和汇总信息，不能当作巡检目标数量。原文子串检查通过不等于语义正确，也不提供准确率或召回率。两个事件各一次运行不能支持总体性能或显著性结论。**',
'', '两场 M 各记录 9 条核验意见；意见中既有合理的待核验事项，也有误判。修改记录数量不能视为纠正错误数量。',
'', '## 3. 开发中暴露的问题与修复','',
'1. v1 两个 M 地理复核输出截断；v2 的苏拉初始提案截断。所有失败、原始请求和费用均保留。v3 提高共同输出容量，要求较短证据，复核采用字段补丁；6 组均完成，未观察到本轮截止时间或 token 阈值超支。',
'2. 历史角色把 01:00—06:00 六个逐小时样本误读成“评价窗口只有 5 小时”。程序验证的连续窗口是 (00:00,06:00]，采样点个数和首末点间隔必须区分。',
'3. 场地角色把巡检任务候选与起飞资格混淆；二者在字段定义中独立。',
'4. 地理角色把“三座加莲花大桥”和“四座”的数量误判为不同；数量相同仍不证明地理身份相同。',
f"5. 三项针对性修复回放均通过预设的确定性检查（{sum(r.get('passed',False) for r in repairs)}/3）。它们是定向开发验证，未替代完整 R/S/M 重新对照，也不是独立人工评价。",
'6. 新增确定性实例装配器：训练/评价风的数值和哈希只从规范数据文件读取；LLM 的 wind_audit 保留为建议文字，不得覆盖数值输入。',
'', '这说明多 Agent 也可能引入或传播错误。论文贡献应落在可审计的分工、质疑、确定性核验和修复机制，并通过后续正式实验评价效果。',
'', '## 4. 历史风数据进展','',
'| 开发事件 | 早于 T0 的训练风暴 | 训练风记录 | 条件域内记录 | 代表情景 | 后续 6 小时评价记录 | 域内评价记录 |',
'|---|---:|---:|---:|---:|---:|---:|',
'| 苏拉 | 40 | 1,025 | 978 | 30 | 6 | 6 |',
'| 摩羯 | 45 | 1,150 | 1,096 | 30 | 6 | 5 |',
'', '训练沿用配对 bootstrap、5,000 抽样、800 选择池、PCG64/seed 42 和原生成器的 forward selection；本轮缩减为 30 个开发情景，是新衍生物。权重由全部 5,000 抽样分配计算，已核查分母、正概率、风矢量、时间拆分和文件哈希。',
'', '此前苏拉 CSV 在 T0 后无记录，但原始 NetCDF 仍有 23 个后续时点；摩羯原始文件有 40 个。已从既有缓存提取声明的 (T0,T0+6h] 窗口，无需新增 CDS 下载。苏拉 6 条均在声明的 0–10 m/s 条件域内；摩羯 6 条有 1 条被排除，评价域外比例 1/6 单独报告。评价风来自事后再分析，不是当时预报。',
'', '实际选择的 ERA5 最近格点是 22.25°N、113.5°E。大潭山坐标是查询参考位置，不能把它写成实际网格坐标。该数据是区域 10 m 风代理。',
'', '拟定 T0：苏拉 2023-09-03 08:00，摩羯 2024-09-06 15:15，均 UTC+08:00。六小时评价窗为开发假设，未代表实际无人机作业安排。',
'', '## 5. 自动检查结果','',
f"- 新增实例数据闸门：{sum(r['passed'] for r in gates)}/{len(gates)} 个受控检查通过，包括错误证据、未知文档、虚构坐标、无依据资格、预测任务强制化、状态和布尔类型错误。",
f"- 历史数据角色：{sum(r.get('exact_error_set_match',False) for r in faults)}/{len(faults)} 个 manifest 条件的错误集合与预设规则一致：正常、单位、文件缺失、哈希、未来训练时间、重复 ID、概率和。",
'- 以上是明确规则与受控故障的开发检查，不代表自然通报上的真实错误率，也不是完整 E4 几何可达性或完整 E6 修复率实验。',
'', '## 6. 费用与日志','',
f"含接口试跑、所有失败版本和修复回放，共 {len(responses)} 次生成调用、{total_usage['total_tokens']:,} tokens。按官方 Flash 人民币高峰价（输入全部按未命中缓存计）累计保守估算 **{total_cost:.4f} 元**，在授权的 10 元以内；实际扣费尚未核对账户账单。",
'', '价格来源：[DeepSeek 官方人民币计价](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)。计价快照保存在 data/pricing_snapshot_20261008.txt。早期统一按 100 元/百万 token 预留仅是粗略规划量，现按官方输入/输出单价重新核算全部历史用量；未重置或漏计早期调用。',
'', 'v1 的截断调用曾未计入方法内计数，已由完整 API 账本生成 all_phase_accounting_reconciliation.json 校正；原始结果仍保留供审查。',
'', '## 7. 尚未运行的部分与下一步','',
'**本轮没有向真实事件的 LBBD 提交不完整实例，真实部署求解次数为 0。** 尚缺经核验的目标几何、起飞场地资格，以及面向通报任务的设备/服务时间等参数接口。没有人工参考标注仅限制正式准确率与遗憾评价，不应单独成为求解器输入的阻塞理由。',
'', '当前仍未完成：正式 E1 准确率、E3 共同参考遗憾、E4 三层几何/部署可行性效果、完整 E6 工具故障修复对照、E7 带优化证书的端到端多档时限，以及独立的协作消融。原有数值实验保持不变。',
'', '下一步开发工作：完善两处苏拉巡检候选的地理匹配；整理起飞场地的可追溯属性并保留资格 unknown；把通报字段接入既有两阶段模型的参数契约；将本轮三类协作误判加入固定回归集。人工参考就绪后再冻结正式测试事件和运行统计比较。',
'', '## 8. 主要文件','']
for label,path in [('v3 运行汇总',OUT/'RSM_summary.json'),('开发指标 CSV',OUT/'RSM_metrics.csv'),('所有版本调用核算',OUT/'all_phase_accounting_reconciliation.json'),('历史故障测试',OUT/'E6_summary.json'),('字段及数值装配结果',OUT/'compiled_instances_summary.json'),('开发协议',BASE/'configs/development_protocol.json')]:
    lines.append(f'- [{label}]({path})')
(BASE/'开发联调实验报告_20261008.md').write_text('\n'.join(lines)+'\n')
write_json(OUT/'delivery_manifest.json',{'files':{str(p.relative_to(BASE)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(BASE.rglob('*')) if p.is_file() and '__pycache__' not in str(p) and p.name not in ['delivery_manifest.json','.probe.lock','.budget.lock']}})
print(json.dumps(summary,ensure_ascii=False,indent=2))
