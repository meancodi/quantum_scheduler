"""Paired trace replay, tuning, post-hoc accuracy evaluation and uncertainty summaries."""
import csv
import json
import math
import sys
from collections import defaultdict
import numpy as np
from scipy.stats import spearmanr, t as student_t
from .supervisor import OUT
from .models import fit, load_solves, predict
from .events import simulate
from .metrics import thresholds, pareto

SEEDS=[7,11,19,23,31]
POLICIES=['fifo','stage_balanced','cpu_adaptive','qonductor_proxy','ibm_proxy','pollux_proxy','proposed']
ABLATIONS=['energy_only','configuration_only','combined','no_shots','no_batch','no_processors','no_global','no_fairness','no_exploration','no_predictor']

def dump(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2,allow_nan=False))

def summarize(values):
    a=np.asarray(values,dtype=float); n=len(a)
    if not n: return dict(n=0)
    std=float(a.std(ddof=1)) if n>1 else 0.
    half=float(student_t.ppf(.975,n-1)*std/math.sqrt(n)) if n>1 else 0.
    return dict(n=n,mean=float(a.mean()),median=float(np.median(a)),std=std,min=float(a.min()),max=float(a.max()),ci95=[float(a.mean()-half),float(a.mean()+half)])

def main():
    large='--large' in sys.argv
    output_dir=OUT/'processed'/('large_mixture' if large else '')
    names=['h6_631','h10_sto','h12_sto','h14_sto'] if large else ['h6_631','h10_sto']
    model=fit(); rows=load_solves()
    catalog={}
    for r in rows:
        t=r['task']; a=(t['shots'],t['batch'],t['threads'])
        catalog[t['name'],t['seed'],a]=dict(r['measurement'],peak_rss_bytes=r['aggregate_peak_rss_bytes'])
    tune=[r for r in rows if r['task']['name']=='h8_sto']
    # Strong fixed allocation: minimize measured processor cost among configurations
    # within 1.6 mHa of the best observed tuning energy (no oracle reference).
    grouped=defaultdict(list)
    for r in tune:
        t=r['task']; grouped[(t['shots'],t['batch'],t['threads'])].append(r['measurement'])
    best=min(np.mean([m['energy'] for m in ms]) for ms in grouped.values())
    eligible=[a for a,ms in grouped.items() if np.mean([m['energy'] for m in ms])<=best+.0016 and len(ms)==5]
    fixed=min(eligible,key=lambda a:np.mean([m['processor_seconds'] for m in grouped[a]])+a[0]*1e-5)
    def run(names,seed,label,shot_cost,stagger,settings=None):
        options={}; settings=dict(settings or {})
        recorded_settings=dict(settings)
        for name in names:
            actions=sorted(a for n,s,a in catalog if n==name and s==seed and a[2]<=4)
            if label=='fifo': actions=[fixed]
            if label in ('cpu_adaptive','no_shots'): actions=[a for a in actions if a[0]==100000]
            if label=='no_batch': actions=[a for a in actions if a[1]==2000]
            if label=='no_processors': actions=[a for a in actions if a[2]==2]
            options[name]=tuple(actions)
        policy=label if label in POLICIES+['energy_only','configuration_only'] else 'proposed'
        active_model=model if label!='no_predictor' else dict(model,cost_beta=[math.log(.05),0,0,0])
        result=simulate([(n,i*stagger,options[n]) for i,n in enumerate(names)],lambda n,a:catalog[n,seed,a],active_model,
                        policy=policy,shot_cost=shot_cost,cpus=4,overhead=settings.pop('overhead',.02),
                        fairness=label!='no_fairness',exploration=label!='no_exploration',global_selection=label!='no_global',
                        progress_weight=settings.pop('progress_weight',1. if label=='combined' else 0.),**settings)
        result.update(label=label,seed=seed,shot_cost=shot_cost,arrival_spacing=stagger,settings=recorded_settings)
        return result
    # Same explicit pilot budget for every policy; choose using tuning observed
    # energy regret then modeled cost. No held-out measurements are consulted.
    tuning={}; pilots=[]
    for policy in POLICIES:
        choices=[]
        for weight in [.1,1.,10.]:
            samples=[run(['h8_sto'],s,policy,1e-5,0,dict(cost_weight=weight)) for s in SEEDS]
            regrets=[max(0,min(h['best_energy'] for h in r['jobs'][0]['history'])-best) for r in samples]
            key=(float(np.mean(regrets))>.0016,float(np.mean(regrets)),float(np.mean([r['makespan'] for r in samples])))
            choices.append((key,weight)); pilots.extend(samples)
        tuning[policy]=min(choices)[1]
    dump(output_dir/'tuning.json',dict(fixed_action=fixed,cost_weights=tuning,selection='observed tuning energy regret, then makespan',pilots=pilots))
    sensitivity=[]
    for parameter,values in [('progress_weight',[0.,.1,1.,10.]),('max_iterations',[10,20,30,50]),('overhead',[0.,.02,.2])]:
        for value in values:
            for seed in SEEDS:
                trial=run(['h8_sto'],seed,'proposed',1e-5,0,{parameter:value,'cost_weight':tuning['proposed']})
                sensitivity.append(dict(parameter=parameter,value=value,seed=seed,makespan=trial['makespan'],jobs=trial['jobs']))
    dump(output_dir/'sensitivity.json',sensitivity)
    evaluations=[]; runs=[]
    for seed in SEEDS:
        for shot_cost in [1e-6,1e-5,1e-4]:
            for stagger in [0.,.5]:
                for label in POLICIES+ABLATIONS:
                    r=run(names,seed,label,shot_cost,stagger,dict(cost_weight=tuning.get(label,tuning['proposed'])))
                    # References are loaded only AFTER the scheduling run has ended.
                    completed=[]
                    for job in r['jobs']:
                        ref=json.loads((OUT/'checkpoints'/job['name']/'evaluation.json').read_text())
                        h=job['history']; target=thresholds(h,ref['energy'])
                        duration=h[-1]['time']-job['arrival'] if h else r['makespan']-job['arrival']
                        completed.append(duration)
                        evaluations.append(dict(strategy=label,seed=seed,shot_cost=shot_cost,arrival_spacing=stagger,name=job['name'],
                            best_energy=h[-1]['best_energy'] if h else None,final_energy=h[-1]['energy'] if h else None,
                            error=abs(h[-1]['best_energy']-ref['energy']) if h else None,reference=ref,
                            shots=h[-1]['shots'] if h else 0,processor_seconds=h[-1]['cumulative_processor_seconds'] if h else 0,
                            actual_cpu_seconds=sum(x.get('cpu_seconds',0) for x in h),iterations=len(h),completion_time=duration,
                            waiting=sum(x['queue_wait'] for x in h),peak_worker_tree_rss=max((x['peak_rss_bytes'] for x in h),default=0),
                            reason=job['reason'],targets=target,makespan=r['makespan']))
                    r['jain_completion_fairness']=sum(completed)**2/(len(completed)*sum(x*x for x in completed))
                    r['quantum_utilization']=sum(x['end']-x['start'] for x in r['timeline'] if x['kind']=='quantum')/r['makespan']
                    r['cpu_utilization']=sum((x['end']-x['start'])*x['processors'] for x in r['timeline'] if x['kind']=='classical')/(4*r['makespan'])
                    runs.append(r)
    dump(output_dir/'replays.json',runs); dump(output_dir/'accuracy.json',evaluations)
    summary={}
    for label in POLICIES+ABLATIONS:
        selected=[e for e in evaluations if e['strategy']==label and e['shot_cost']==1e-5 and e['arrival_spacing']==0]
        rs=[r for r in runs if r['label']==label and r['shot_cost']==1e-5 and r['arrival_spacing']==0]
        summary[label]=dict(makespan=summarize([r['makespan'] for r in rs]),error_mha=summarize([1000*e['error'] for e in selected if e['error'] is not None]),
            processor_seconds=summarize([sum(e['processor_seconds'] for e in selected if e['seed']==s) for s in SEEDS]),
            shots=summarize([sum(e['shots'] for e in selected if e['seed']==s) for s in SEEDS]),
            thresholds={tol:dict(successes=sum(e['targets'][tol]['success'] for e in selected),total=len(selected),
                excluded=[dict(name=e['name'],seed=e['seed']) for e in selected if not e['targets'][tol]['success']],
                time_success_only=summarize([e['targets'][tol]['first']['time'] for e in selected if e['targets'][tol]['success']])) for tol in ['0.0016','0.005','0.01','0.025','0.05']})
    paired={}
    for policy in POLICIES[:-1]:
        differences=[]
        for seed in SEEDS:
            pair={r['label']:r['makespan'] for r in runs if r['seed']==seed and r['shot_cost']==1e-5 and r['arrival_spacing']==0}
            differences.append(pair['proposed']-pair[policy])
        paired[policy]=summarize(differences)
    dump(output_dir/'summary.json',dict(strategies=summary,paired_makespan_difference_seconds=paired,aggregate_runs=len(runs),molecular_jobs=len(evaluations)))
    # Prediction validation uses held-out observations, never model refitting.
    predictions=[]
    for r in rows:
        if r['task'].get('split') not in ('held_out','scaling'): continue
        t=r['task']; action=(t['shots'],t['batch'],t['threads']); _,cost=predict(model,None,action)
        predecessors=[a for n,s,a in catalog if n==t['name'] and s==t['seed'] and a[2]==t['threads'] and a[0]<=action[0] and a[1]<=action[1] and a[:2]!=action[:2]]
        previous=max(predecessors,key=lambda a:(a[0],a[1])) if predecessors else None
        gain,_=predict(model,previous[:2] if previous else None,action)
        actual_gain=max(0,catalog[t['name'],t['seed'],previous]['energy']-r['measurement']['energy']) if previous else None
        predictions.append(dict(name=t['name'],seed=t['seed'],predicted_cost=cost,actual_cost=r['measurement']['classical_seconds'],predicted_gain=gain,actual_gain=actual_gain))
    cost_diff=np.array([p['predicted_cost']-p['actual_cost'] for p in predictions]); pairs=[p for p in predictions if p['actual_gain'] is not None]
    gain_diff=np.array([p['predicted_gain']-p['actual_gain'] for p in pairs])
    correlation=float(spearmanr([p['predicted_gain']/p['predicted_cost'] for p in pairs],[p['actual_gain']/p['actual_cost'] for p in pairs]).statistic)
    dump(output_dir/'predictions.json',dict(rows=predictions,cost_mae=float(np.abs(cost_diff).mean()),cost_rmse=float(np.sqrt(np.mean(cost_diff**2))),gain_mae=float(np.abs(gain_diff).mean()),gain_rmse=float(np.sqrt(np.mean(gain_diff**2))),utility_rank_correlation=correlation if math.isfinite(correlation) else None))
    # Equal-budget checkpoints: best visible energy at the same modeled wall limit.
    budgets=[]
    for r in runs:
        for limit in [.1,1.,5.,10.]:
            for j in r['jobs']:
                observed=[h for h in j['history'] if h['time']<=limit]
                ref=json.loads((OUT/'checkpoints'/j['name']/'evaluation.json').read_text())
                budgets.append(dict(strategy=r['label'],seed=r['seed'],name=j['name'],budget_seconds=limit,shot_cost=r['shot_cost'],arrival_spacing=r['arrival_spacing'],observed=bool(observed),error=abs(observed[-1]['best_energy']-ref['energy']) if observed else None))
    dump(output_dir/'equal_budget.json',budgets)
    dump(output_dir/'pareto.json',pareto([dict(strategy=k,error=v['error_mha']['mean'],cost=v['makespan']['mean']) for k,v in summary.items()]))
    print(json.dumps(dict(fixed=fixed,runs=len(runs),jobs=len(evaluations),proposed=summary['proposed'],fifo=summary['fifo']),indent=2))

if __name__=='__main__': main()
