"""Produce traceable results, reports and tables without modifying frozen inputs."""
from pathlib import Path
import json,csv,statistics,hashlib
from collections import defaultdict
BASE=Path(__file__).parent.resolve();PROJECT=BASE.parents[1]
def read(p):return json.loads((BASE/p).read_text())
def save(p,o):
 path=BASE/p;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def table_csv(path,rows):
 with (BASE/path).open('w',newline='',encoding='utf-8-sig') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def mdtable(headers,rows):return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |']+['| '+' | '.join(map(str,r))+' |' for r in rows])
def main():
 front=read('results/frontend_summary.json');cost=read('results/budget_summary.json');source=read('data/source_manifest.json');wind=read('results/future_wind_extraction.json');policy=read('configs/development_protocol.json')
 methods=[]
 for arm in ['R','S','M','M_no_geo_role','M_no_history_role','M_no_feedback']:
  runs=[r for r in front if r['method']==arm];times=[r['full_pipeline_seconds'] for r in runs]
  methods.append({'method':arm,'repetitions':len(runs),'structured_frontend_completed':sum(r.get('frontend_status')=='COMPLETED' for r in runs),
   'nonempty_numeric_certificates':sum(bool(r.get('tolerance_certified')) for r in runs),'complete_input_gate_passed':sum(r.get('complete_input_gate')=='PASS' for r in runs),
   'seconds_mean':statistics.mean(times),'seconds_min':min(times),'seconds_max':max(times),'tokens_total':sum(r['tokens'] for r in runs),
   'conservative_cost_total_cny':sum(r['actual_conservative_call_cost_cny'] for r in runs),'generation_calls_total':sum(r['calls'] for r in runs),
   'http_review_concurrency_max':max(r.get('peak_review_http_concurrency',0) for r in runs),'full_real_semantic_accuracy':None,'real_regret':None})
 table_csv('results/method_comparison.csv',methods)
 links=[{'id':s['id'],'event_id':s['event_id'],'title':s['title'],'url':s['url'],'published':s['publication_time'],'admitted':s['time_admitted'],'historical_version_verified':False} for s in source if s['status']=='ARCHIVED']
 table_csv('results/source_links.csv',links)
 wm=[]
 for p in sorted((BASE/'data/runtime').glob('*wind_manifest.json')):
  m=json.loads(p.read_text());wm.append({'event_id':m['event_id'],'T0':m['T0'],'training_storms':m['training_storm_count'],'training_rows':m['training_rows'],
   'in_domain_training_rows':m['conditional_training_rows'],'evaluation_rows':m['evaluation_rows'],'in_domain_evaluation_rows':m['evaluation_in_domain_rows'],
   'excluded_evaluation_mass':m['evaluation_excluded_probability_mass'],'actual_grid_lat':m['evaluation_grid']['latitude'],'actual_grid_lon':m['evaluation_grid']['longitude']})
 table_csv('results/wind_coverage.csv',wm)
 mult=read('results/multibase_summary.json') if (BASE/'results/multibase_summary.json').exists() else []
 mono=read('results/multibase_monolithic_summary.json');joined=[]
 for p in [1,2,3]:
  rs=[r for r in mult if r['p']==p]
  if not rs:continue
  ownlb=max(r['LB'] for r in rs);ownub=min(r['UB'] for r in rs);lm=next((r['monolithic'] for r in mono if r['p']==p and 'monolithic' in r),{})
  lows=[ownlb];ups=[ownub]
  if lm.get('best_bound') is not None:lows.append(lm['best_bound'])
  if lm.get('objective') is not None:ups.append(lm['objective'])
  lb,ub=max(lows),min(ups)
  joined.append({'p':p,'lbbd_LB_best':ownlb,'lbbd_UB_best':ownub,'lbbd_tolerance_certified_runs':sum(bool(r['tolerance_certified']) for r in rs),
   'lbbd_seconds_min':min(r['pipeline_seconds'] for r in rs),'lbbd_seconds_max':max(r['pipeline_seconds'] for r in rs),
   'lbbd_returned_before_30s':sum(r['certificate_returned_within_30s'] for r in rs),
   'cross_solver_LB':lb,'cross_solver_UB':ub,'cross_solver_abs_gap':max(0,ub-lb),'cross_solver_gap_over_UB':max(0,ub-lb)/abs(ub),
   'monolithic_status':lm.get('status'),'scope':'synthetic_three_location_fixed_fleet_6_wind'})
 if joined:table_csv('results/multibase_bounds.csv',joined)
 chain=[]
 for name in ['event_extension_v2_20261009','next_stage_campaign_20261009','next_stage_campaign_v2_20261009','next_stage_campaign_v3_20261009','next_stage_campaign_v4_20261009']:
  b=PROJECT/'output'/name;man=json.loads((b/'frozen_protocol.json').read_text());bad=[k for k,h in man.items() if not (b/k).exists() or hashlib.sha256((b/k).read_bytes()).hexdigest()!=h]
  chain.append({'package':name,'frozen_files_checked':len(man),'modified_paths':bad});assert not bad
 save('results/frozen_input_verification.json',chain)
 summary={'phase':'development_experiments_not_formal_semantic_comparison','reports_new':4,'reports_admitted_total':sum(s['time_admitted'] for s in source),
  'target_geo_features_total':len(read('data/geography_registry.json')),'abstract_base_sites':len(read('configs/idealized_assumptions.json')['sites']),
  'wind_coverage':wm,'method_summary':methods,'multi_base_bounds':joined,'budget':cost,'human_reference_available':False,'all_report_incidents_represented':False,
  'pending_unlocated_damage_queue':True,'formal_semantic_accuracy':None,'real_deployment_regret':None,
  'cumulative_authorized_cap_cny':10,'all_previous_frozen_inputs_unchanged':True}
 save('results/execution_summary.json',summary)
 times=mdtable(['方法','已完成前端','非空任务数值证书','平均端到端秒','两轮 tokens','两轮保守费用/元','复核 HTTP 并发'],
  [[m['method'],f"{m['structured_frontend_completed']}/2",f"{m['nonempty_numeric_certificates']}/2",f"{m['seconds_mean']:.3f}",m['tokens_total'],f"{m['conservative_cost_total_cny']:.6f}",m['http_review_concurrency_max']] for m in methods])
 windtab=mdtable(['事件','T0（UTC+8）','训练风暴/记录','条件域内训练记录','未来6小时覆盖','域内小时','排除质量'],
  [[m['event_id'],m['T0'],f"{m['training_storms']}/{m['training_rows']}",m['in_domain_training_rows'],m['evaluation_rows'],m['in_domain_evaluation_rows'],f"{m['excluded_evaluation_mass']:.1%}"] for m in wm])
 newids={'RAGASA_2025_MUSEUM','RAGASA_2025_SPORT_PRE_CUTOFF','RAGASA_2025_SCHOOLS','RAGASA_2025_IAM_RECOVERY'}
 sourcetab=mdtable(['新资料','发布时间（UTC+8）','原文链接'],[[s['title'],s['published'],f"[官网]({s['url']})"] for s in links if s['id'] in newids])
 multtab=mdtable(['p','LBBD 自身 LB','LBBD 自身 UB','30s容差证书/2','交叉核验 LB','交叉核验 UB','相对 UB 间隙'],
  [[m['p'],f"{m['lbbd_LB_best']:.9f}",f"{m['lbbd_UB_best']:.9f}",m['lbbd_tolerance_certified_runs'],f"{m['cross_solver_LB']:.9f}",f"{m['cross_solver_UB']:.9f}",f"{m['cross_solver_gap_over_UB']:.2%}"] for m in joined]) if joined else '数值实验尚在运行，结果不作预填。'
 report=f'''# 五阶段执行报告（2026-10-09）

## 1. 执行状态和版本

- 具体通报补充：已归档4篇新增官方通报，累计10篇通过既定T0及前96小时窗口筛选；原后截止时间体育通报仍排除。
- 地理登记与留出风：登记海事博物馆现时OSM设施边界，地理登记共3处设施；所有3个事件的未来6小时均已实际覆盖。
- 前端并行修复：财务锁只保护预约与结算，HTTP在锁外执行；真实请求时间戳显示M的3个复核请求同时执行。模拟并发、重复调用、缓存与失败费用保留检查通过。
- 全流程计时与额度匹配消融：最终v4已完成2轮R/S/M和3种消融；每个LLM方法均5个新请求，统一输出、token、时间及0.5元保守费用上限。移除角色时以通用证据复核替代；无反馈仍执行复核但向修订阶段屏蔽结果。
- 多基地条件实验：固定每类3架、共9架，四个抽象基地，比较p=1,2,3；独立v3数值批次重跑2轮30秒LBBD并用完整MILP核对p=2,3；v4复用经hash确认逐字相同的数值输入和结果，不将复用称为新增计时。

v1保留S复核截断及JSON错误；v2修复系统提示并保留未定位队列，但S重复发送既有文档。v3去除S冗余输入并独立计时；最后审计发现其共享风清单仍含留出期覆盖统计。v4把目标事件未来数据和统计字段从前端及决策编译中隔离，独立新跑两轮。此前版本用于开发诊断；最终T0隔离对照只使用v4。前两版失败、开销及结果均保留，所有冻结输入核验未改变。版本是开发改进记录，不能选取v3的结果冒充未经调试的正式留出实验。

## 2. 新通报与固定信息截止

{sourcetab}

樺加沙固定T0仍为2025-09-25 00:45。博物馆公告给出明确设施名称及水浸、清理维修信息，可以按已声明任务规则提出点巡检候选。体育公告列出的重开设施不能反推为损坏对象；“其餘的體育設施”、未具名受浸学校、未具名绿化设施均不能自动变成具体点坐标。检索是有界的资料补充，并未证明通报全集已穷尽；韋帕、小犬当前仍无可编译点任务，空提案不等于实际无灾损。

当前网页发布时间早于T0已核对；网页在历史T0时的版本尚未认证。因此本实验是时间有序的历史回溯开发实验，不称为历史原时点在线部署测试。

## 3. 地理登记及风补齐

博物馆设施：OSM way206824050；代理点22.18595275 N、113.53055165 E，由已归档设施边界包围盒中点计算。历史几何和真实飞行目标点仍未核验。程序核对对象名称、节点、版本、源文件hash及坐标范围，LLM输出字段仍须保持ID/坐标为空，由确定性编译器赋值。

B04是在博物馆代理点以西200米构造的共同抽象基地，和既有B01–B03在API调用前冻结；不认定为真实适航场地。设备、服务时间和场地可用性沿用已授权的理想化共同参数。

{windtab}

韋帕缺失时段实际通过CDS下载2019-07-31、2019-08-01的小范围u10/v10 NetCDF，未用后续时段代替，也未作插值。请求ID、输入及文件hash见`results/cds_supplement_status.json`。原桌面风管道未改动。

申请/查找参考位置是22.16N、113.565E；本批NetCDF实际最近格点为22.25N、113.50E，应按实际网格坐标披露。它是区域10m再分析代理，不能写成大潭山站实测风、航高风或建筑订正风。气象from风向按u=-s sin d、v=-s cos d转换；实际单位m s**-1。

训练整场风暴时序严格在T0之前，并排除目标SID；每事件5000候选、800选取池、30个正概率代表、种子42，正权重总和为1。本批是发展版30情景，不能混写成原正式150情景。未来6个逐小时向量各自作为静态条件评价情景，不是飞行中动态风场；本次补齐数据并未生成真实执飞结果。决策之后独立评价樺加沙已固定的B04部署，六个未来情景的回溯数值目标为0.067670193386，上下界相同且独立检查通过；它不是人工参考regret，也不表示无人机已实际执飞。韋帕未来6小时有50%超出<=10m/s作业域，该质量已保留并报告，不将条件域证书扩展到域外。

## 4. 最终前端对照和全流程时间

{times}

时间包含归档文件冷读/hash检查、共享只读工具束、全新LLM请求、严格编译、分配剩余60秒预算的2进程情景LBBD、独立检查及中间结果写入；最终汇总JSON写入不计入。官方网页与OSM的网络归档时间另记在`results/source_supplement.json`，不能把缓存读取时间称为全网实时检索时间。30秒指标是实际观测完成时间，未声称另外执行过30秒受限前端。

额度匹配指相同可用上限，不指把实际消耗强制补到同一值。S保留一个连续会话作顺序自查，M使用独立角色并行复核；S与M的实际tokens不同，费用及tokens已完整报告。所有方法读取相同冻结文档、地理登记、设备假设及风清单；工具束由确定性协调程序读取，当前没有开放式自主网络搜索或自主调整风情景的LLM规划器。

**完整输入与任务子集必须分开解释。** 最终S/M的提案均保留未定位灾损记录；具体每次排除项见原始结果，所以完整输入门仍阻止直接求解全部提案。附加条件实验只求解满足原文、字段和唯一地理匹配的已接纳命名点任务，所有排除项另存`compiled.json/excluded_record_queue`。存在时，S/M的数值证书仅针对海事博物馆点任务子集；它们不是全部澳门灾损的决策证书。R的字段门通过也只说明R自己提交的提案可编译，不能证明R提案覆盖完整真实需求。

在相同单点实例下，有非空输入的运行均得到LB=UB=0.066196259893，选择共同假设基地B04；既有独立检查核对覆盖、驻机、时间、风物理、能量、成本及加权CVaR。

空提案、被字段规则拒收的记录和未定位队列按实际运行结果保留。各消融是否保留同一个点任务以对照表及compiled.json为准；不能解释空模型为该时点不存在巡检需求，也不能从两轮开发结果断言某角色必不可少。

最终v4的三种消融均在两轮中得到与M相同的单点任务、基地和数值目标，未观察到可识别的部署目标收益；此前开发版本的拒收和空模型现象不能替代这个最终结果。

每方法仅2轮、仅樺加沙有非空点任务，无人工参考集。可报告结构通过、精确引用、开销、并发、可编译性和有条件的数值证书；不能报告Precision/Recall/F1、语义正确率、多Agent显著优越或真实决策regret。精确原文子串匹配亦不能代替语义核验。

## 5. 多基地条件实验与交叉核验

{multtab}

三地点压力实例组合博物馆、氹仔中央公园泳池和路环小型赛车场的已登记代理几何。后两处来自旧事件资料：**这是构造的空间压力实例，不能写成樺加沙实际同时受损的三处设施。** 机队固定为每类3架，所有p使用同一硬件、任务、四个基地和6个风向量；6情景由同一30情景确定性聚合而来，保留5000权重计数和全部映射。只有p改变。

表中“交叉核验”取同一数值实例的两个求解器有效下界最大值、经检查的可行上界最小值；不将完整MILP下界标成LBBD产生的割。p=3完整MILP核验得到OPTIMAL，目标0.108082531777，与LBBD可行上界一致；p=2完整MILP在30秒限额内仍未证最优，其有效下界约0.109817954205。LBBD仍须按自身界和停止状态报告，不能把事后最优性核验改写为LBBD已在30秒内收敛。

相对UB间隙在本报告按(UB-LB)/abs(UB)计算；旧核心字段relative_gap使用max(1,abs(UB))缩放，小于1的目标时不能直接当成标准相对最优性百分比。完整流水线包括收尾及检查，超出名义30秒的运行会如实标为未在截止前返回，不删去超时开销。

本设置开站与闲置机成本为0、服务时间2分钟、软截止30分钟；观测到的收益主要反映基地布局、飞行成本及完工时间。不能将此结果推广为真实多基地经济收益或风险厌恶必然改变驻机方案。

实际50个API请求的共享工具结果已检查，均不含目标未来风的覆盖、排除质量或其他留出期统计字段。禁止访问未来风CSV时，三个事件的决策编译仍能运行；证据见`results/final_holdout_isolation_check.json`。目标未来风仅在驻机决策保存后由离线评价脚本读取。

## 6. 费用及复现

最终v4：50个付费请求、{cost['new_tokens']} tokens，保守核算{cost['stage_accounted_cny']:.6f}元。包含此前试跑、失败和全部开发版本的累计保守核算为{cost['conservative_accounted_cny']:.6f}元，小于用户授权10元。按官方Flash高峰价格、所有输入均作缓存未命中计入；这不是提供商实际账单。无未结算调用或自动HTTP重试。

协议和输入：`frozen_protocol.json`、`configs/development_protocol.json`；原始请求/响应及时间戳：`results/campaign/api_ledger.jsonl`及`calls/`；每次运行：`results/campaign/runs/`；离线留出评价：`results/offline_holdout_evaluation.json`；总体机器可读摘要：`results/execution_summary.json`；对照表：`results/method_comparison.csv`；风覆盖：`results/wind_coverage.csv`；多基地：`results/multibase/`与`multibase_bounds.csv`；完整MILP：`results/multibase_monolithic/`。

已生成10篇文档的空参考标注模板，没有自动生成或填入任何金标准。正式比较下一步应冻结新事件/资料版本及独立参考集，在完成标注后重新评估；本批发展版结果和空结果均不能充当人工参考标注。
'''
 (BASE/'执行报告.md').write_text(report)
 (BASE/'README.md').write_text('# 最终开发实验包 v4\n\n主报告：[执行报告](执行报告.md)。\n\n- [总体摘要](results/execution_summary.json)\n- [方法对照](results/method_comparison.csv)\n- [官方通报链接](results/source_links.csv)\n- [风覆盖](results/wind_coverage.csv)\n- [多基地界](results/multibase_bounds.csv)\n- [研究框架](研究框架更新.md)\n- [空参考标注模板](annotation/参考标注空模板.csv)\n\n前端运行命令：`OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 src/run_campaign.py`。已有运行会读取结果缓存并核对冻结文件，不重复计费；新版本须先建立新协议和新call ID，不能覆盖旧数据。\n\n本包是开发实验，不含人工语义金标准。点任务子集的数学证书不能证明灾情需求完整性。\n')
 print(json.dumps({'report':str(BASE/'执行报告.md'),'methods':len(methods),'multi_base_results':len(mult),'cumulative_cost':cost['conservative_accounted_cny'],'frozen_versions_verified':len(chain)},ensure_ascii=False))
if __name__=='__main__':main()
