"""Create tables and vector figures strictly from recorded campaign outputs."""
import json,math,shutil
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from campaign_solver import save_json
R=Path(__file__).resolve().parents[1]
P=R.parent/'experiment_revision_20261007/source'
def read(n):return json.loads((R/'results'/n).read_text())
def main():
    s2=pd.DataFrame(read('S2_summary.json'));s1=pd.DataFrame(read('S1_summary.json'))
    e2=pd.DataFrame(read('E2_summary.json'));e5=pd.DataFrame(read('E5_summary.json'));e7=pd.DataFrame(read('E7_summary.json'))
    assert len(s2)==48 and len(s1)==8 and len(e2)==762 and len(e5)==24 and len(e7)==16
    for name,d in [('S1',s1),('S2',s2),('E2',e2),('E5',e5),('E7',e7)]:
        d.to_csv(R/f'results/{name}_flat.csv',index=False)
    stats=[]
    for (factor,level),g in e2.groupby(['factor','level'],sort=False):
        valid=g[g['eval_upper'].notna()]
        stats.append(dict(factor=factor,level=level,n=len(g),reference_feasible=len(valid),
            site_ineligible=int((g.evaluation_status=='SITE_INELIGIBLE').sum()),
            evaluation_failures=int(g.evaluation_status.isin(['INFEASIBLE','SITE_INELIGIBLE']).sum()),
            no_deployment=int((g.evaluation_status=='NO_DEPLOYMENT').sum()),
            tolerance_certified=int((g.status=='TOLERANCE_CERTIFIED').sum()),
            mean_regret_lower=float(valid.regret_lower.mean()),mean_regret_upper=float(valid.regret_upper.mean()),
            mean_delta_lower=float(valid.delta_lower.mean()),mean_delta_upper=float(valid.delta_upper.mean()),
            max_regret_upper=float(valid.regret_upper.max())))
    save_json(R/'results/E2_aggregated.json',stats);pd.DataFrame(stats).to_csv(R/'results/E2_aggregated.csv',index=False)
    s2med=s2.groupby(['scenario_count','workers','master_resolve_policy','priority'],as_index=False).agg(
        median_seconds=('seconds','median'),min_seconds=('seconds','min'),max_seconds=('seconds','max'),
        master_calls=('master_calls','first'),certified_pairs=('certified_pairs','first'))
    s2med.to_csv(R/'results/S2_aggregated.csv',index=False)
    info=dict(E2_status=e2.status.value_counts().to_dict(),E2_evaluation=e2.evaluation_status.value_counts().to_dict(),
        E2_positive_delta=int((e2.delta_lower>1e-7).sum()),E2_negative_delta=int((e2.delta_upper< -1e-7).sum()),
        E2_max_eval_interval=float((e2.eval_upper-e2.eval_lower).max()),
        S1_status=s1.status.value_counts().to_dict(),S2_status=s2.status.value_counts().to_dict(),
        E7_status=e7.status.value_counts().to_dict(),E7_valid_certificates=int(e7.certificate_valid.sum()),
        E7_max_overrun=float(e7.deadline_overrun_seconds.max()),
        E5_comparison=e5.groupby('variant').agg(n=('reference','size'),reference_feasible=('eval_upper','count'),mean_delta=('delta_upper','mean'),
           mean_regret=('regret_upper','mean'),mean_cvar=('eval_cvar','mean')).reset_index().to_dict('records'))
    save_json(R/'results/campaign_summary.json',info)
    plt.rcParams.update({'font.size':9,'axes.spines.top':False,'axes.spines.right':False,
        'pdf.fonttype':42,'ps.fonttype':42,'savefig.bbox':'tight'})
    colors=['#1d5f91','#bd5a2b','#3c896d']
    for language in ['en','zh']:
        plt.rcParams['font.family']='DejaVu Sans' if language=='en' else 'Arial Unicode MS'
        cn=language=='zh';fig,axs=plt.subplots(2,2,figsize=(7.2,5.3),layout='constrained')
        for ax,factor,title,xlab in [
          (axs[0,0],'P1_deleted_targets','遗漏目标' if cn else 'Deleted targets','删除数量' if cn else 'Number deleted'),
          (axs[0,1],'P3_coordinate_shift_m','坐标偏移' if cn else 'Coordinate shifts','距离（米）' if cn else 'Shift (m)'),
          (axs[1,0],'P6_speed_scale','风速比例偏差' if cn else 'Wind-speed bias','比例' if cn else 'Multiplier')]:
            g=pd.DataFrame(stats);g=g[g.factor==factor].sort_values('level')
            ax.plot(g.level,g.mean_delta_upper,'o-',color=colors[0])
            ax.axhline(0,c='0.65',lw=.6);ax.set_title(title,loc='left',fontsize=10)
            ax.set(xlabel=xlab,ylabel='平均性能变化' if cn else r'Mean $\Delta_{input}$');ax.grid(alpha=.2)
        g=pd.DataFrame(stats);g=g[g.factor=='P4_invalid_sites'].sort_values('level');ax=axs[1,1]
        ax.bar(g.level,g.site_ineligible/g.n,color=colors[1],width=.45)
        ax.set(ylim=(0,1),xticks=g.level,xlabel='加入的无资格站点数' if cn else 'False sites added',
               ylabel='资格失败比例' if cn else 'Site-admissibility failure rate')
        ax.set_title('错误站点准入' if cn else 'False site admission',loc='left',fontsize=10)
        fig.savefig(R/f'figures/input_error_{language}.pdf');fig.savefig(R/f'figures/input_error_{language}.png',dpi=160);plt.close(fig)
        fig,axs=plt.subplots(1,2,figsize=(7.2,2.8),layout='constrained')
        for ax,sc in zip(axs,[30,150]):
            g=s2med[(s2med.scenario_count==sc)&(s2med.master_resolve_policy=='after_each_batch')]
            for n,priority in enumerate(['probability','tail']):
                a=g[g.priority==priority].sort_values('workers')
                ax.plot(a.workers,a.median_seconds,'o-',color=colors[n],label=(['概率排序','尾部排序'][n] if cn else priority))
                ax.fill_between(a.workers,a.min_seconds,a.max_seconds,color=colors[n],alpha=.14)
            ax.set(title=(f'{sc} 个情景' if cn else f'{sc} scenarios'),xlabel='工作进程数' if cn else 'Workers',
                   ylabel='用时（秒）' if cn else 'Wall time (s)',xticks=[1,2]);ax.legend(frameon=False);ax.grid(alpha=.2)
        fig.savefig(R/f'figures/parallel_{language}.pdf');fig.savefig(R/f'figures/parallel_{language}.png',dpi=160);plt.close(fig)
        # Representative 150-scenario bound path; actual recorded timestamps.
        r=read('S2/S150_r0_w2_after_each_batch_probability.json')
        logs=r['logs'];t=[0]+[a['elapsed'] for a in logs];lb=[0]+[a['LB'] for a in logs];ub=[np.nan]+[a['UB'] for a in logs]
        fig,ax=plt.subplots(figsize=(6.5,2.8),layout='constrained')
        ax.step(t,lb,where='post',label='LB',color=colors[0]);ax.step(t,ub,where='post',label='UB',color=colors[1])
        ax.set(xlabel='时间（秒）' if cn else 'Elapsed time (s)',ylabel='风险目标界' if cn else 'Risk-objective bound')
        ax.legend(frameon=False);ax.grid(alpha=.2)
        fig.savefig(R/f'figures/bounds_{language}.pdf');fig.savefig(R/f'figures/bounds_{language}.png',dpi=160);plt.close(fig)
        for stem in ['input_error','parallel','bounds']:
            shutil.copyfile(R/f'figures/{stem}_{language}.pdf',P/f'figures/{stem}_{language}.pdf')
    print(json.dumps(info,indent=2),flush=True)

if __name__=='__main__':main()
