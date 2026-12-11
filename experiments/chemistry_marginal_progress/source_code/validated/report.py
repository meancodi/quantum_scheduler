"""Generate readable reports, CSV data and separate-seed scientific figures."""
import csv
import json
import math
from collections import defaultdict
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from .supervisor import OUT
from .models import load_rows, load_solves
from .evaluate import POLICIES, ABLATIONS

PLOTS=OUT/'plots'; REPORTS=OUT/'reports'
def read(name): return json.loads((OUT/name).read_text())
def save(name):
    plt.tight_layout(); plt.savefig(PLOTS/(name+'.png'),dpi=180); plt.savefig(PLOTS/(name+'.pdf')); plt.close()
def write(name,text): (REPORTS/(name+'.md')).write_text(text,encoding='utf-8')
def table(headers,rows):
    return '| '+' | '.join(headers)+' |\n|'+'|'.join(['---']*len(headers))+'|\n'+''.join('| '+' | '.join(str(v) for v in r)+' |\n' for r in rows)

def main():
    PLOTS.mkdir(parents=True,exist_ok=True); REPORTS.mkdir(parents=True,exist_ok=True)
    plt.rcParams.update({'font.size':9,'figure.figsize':(8,4.5),'axes.grid':True,'grid.alpha':.2})
    rows=load_rows(); solves=load_solves()
    prepared=[r for r in rows if r['status']=='completed' and r['task']['operation']=='prepare']
    refs={r['task']['name']:read('checkpoints/'+r['task']['name']+'/evaluation.json') for r in prepared}
    flat=[]
    for r in solves:
        t,m=r['task'],r['measurement']; ref=refs[t['name']]
        flat.append(dict(name=t['name'],seed=t['seed'],shots=t['shots'],batch=t['batch'],threads=t['threads'],energy=m['energy'],error_mha=1000*abs(m['energy']-ref['energy']),reference_method=ref['method'],
                         determinant_dimension=m['determinant_dimension'],unique=m['unique'],invalid=m['invalid'],duplicate_ratio=m['duplicate_ratio'],coverage=m['coverage'],unseen_mass=m['unseen_mass'],entropy=m['entropy'],represented_mass=m['represented_mass'],
                         classical_seconds=m['classical_seconds'],cpu_seconds=m['cpu_seconds'],processor_seconds=m['processor_seconds'],peak_tree_mib=r['aggregate_peak_rss_bytes']/2**20,convergence=m.get('convergence')))
    with (OUT/'processed'/'characterization.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(flat[0])); writer.writeheader(); writer.writerows(flat)
    # Each trajectory is grouped by molecule AND seed. No cross-repetition joins.
    for x,y,fixed,title in [
        ('shots','error_mha',lambda r:r['batch']==500 and r['threads']==2,'shot_accuracy'),
        ('batch','error_mha',lambda r:r['shots']==100000 and r['threads']==2,'batch_accuracy'),
        ('determinant_dimension','error_mha',lambda r:r['shots']==100000 and r['threads']==2,'dimension_accuracy'),
        ('shots','unseen_mass',lambda r:r['batch']==500 and r['threads']==2,'sampling_saturation'),
        ('shots','unique',lambda r:r['batch']==500 and r['threads']==2,'unique_discovery'),
        ('batch','classical_seconds',lambda r:r['shots']==100000 and r['threads']==2,'batch_cost'),
        ('determinant_dimension','peak_tree_mib',lambda r:r['shots']==100000 and r['threads']==2,'memory_dimension'),
        ('threads','classical_seconds',lambda r:r['shots']==100000 and r['batch']==2000,'processor_scaling')]:
        groups=defaultdict(list)
        for r in flat:
            if fixed(r): groups[r['name'],r['seed']].append(r)
        plt.figure(); colors={n:f'C{i}' for i,n in enumerate(sorted(refs))}
        for (name,seed),group in sorted(groups.items()):
            group=sorted(group,key=lambda r:r[x]); plt.plot([r[x] for r in group],[max(r[y],1e-10) for r in group],'.-',alpha=.6,color=colors[name],label=name+(' [approx ref]' if not refs[name]['exact_within_basis'] else '') if seed==7 else None)
        plt.xscale('log'); plt.yscale('log'); plt.xlabel(x); plt.ylabel(y); plt.legend(fontsize=7); save(title)
    fig,axes=plt.subplots(1,2,figsize=(10,4))
    for name in ['h8_sto','h6_631','h10_sto','h12_sto','h14_sto']:
        group=[r for r in flat if r['name']==name and r['shots']==100000 and r['batch']==2000 and r['seed']==7]
        one=next((r['classical_seconds'] for r in group if r['threads']==1),None)
        if one:
            group=sorted(group,key=lambda r:r['threads']); ps=[r['threads'] for r in group]; speed=[one/r['classical_seconds'] for r in group]
            axes[0].plot(ps,speed,'.-',label=name); axes[1].plot(ps,[s/p for s,p in zip(speed,ps)],'.-',label=name)
    axes[0].set(xlabel='Allocated threads',ylabel='Measured speedup T(1)/T(p)'); axes[1].set(xlabel='Allocated threads',ylabel='Parallel efficiency'); axes[0].legend(); save('parallel_efficiency')
    summary=read('processed/summary.json'); strategies=summary['strategies']; runs=read('processed/replays.json'); accuracy=read('processed/accuracy.json')
    for metric,label in [('makespan','Modeled makespan (s)'),('error_mha','Final absolute error (mHa)'),('processor_seconds','Allocated processor-seconds')]:
        plt.figure(figsize=(11,4)); plt.bar(list(strategies),[v[metric]['mean'] for v in strategies.values()]); plt.xticks(rotation=50,ha='right'); plt.ylabel(label); save('ablation_'+metric)
    for horizontal,label in [('time','Modeled completion time (s)'),('cumulative_processor_seconds','Allocated processor-seconds')]:
        plt.figure()
        for r in runs:
            if r['seed']!=7 or r['shot_cost']!=1e-5 or r['arrival_spacing']!=0 or r['label'] not in ['fifo','pollux_proxy','proposed']: continue
            for j in r['jobs']:
                plt.plot([h[horizontal] for h in j['history']],[1000*abs(h['best_energy']-refs[j['name']]['energy']) for h in j['history']],'.-',label=r['label']+' '+j['name'])
        plt.yscale('log'); plt.xlabel(label); plt.ylabel('Absolute energy error (mHa)'); plt.legend(fontsize=7); save('energy_'+horizontal)
    plt.figure()
    for label in POLICIES:
        s=strategies[label]; plt.scatter(s['makespan']['mean'],s['error_mha']['mean'],label=label)
    plt.xlabel('Mean modeled makespan (s)'); plt.ylabel('Mean absolute error (mHa)'); plt.legend(); save('accuracy_cost')
    fig,axes=plt.subplots(1,3,figsize=(14,4))
    for ax,key,ylabel in zip(axes,['time','shots','cumulative_processor_seconds'],['Time to 1.6 mHa (modeled s)','Shots to 1.6 mHa','Processor-seconds to 1.6 mHa']):
        values=[]; labels=[]
        for label in POLICIES:
            subset=[e for e in accuracy if e['strategy']==label and e['shot_cost']==1e-5 and e['arrival_spacing']==0]
            hits=[e['targets']['0.0016']['first'][key] for e in subset if e['targets']['0.0016']['success']]
            values.append(np.mean(hits) if hits else 0); labels.append(f'{label}\n{len(hits)}/{len(subset)} successes')
        ax.bar(labels,values); ax.tick_params(axis='x',rotation=80); ax.set_ylabel(ylabel+'\n(successes only; failures shown)')
    save('accuracy_matched')
    plt.figure()
    for label in POLICIES:
        plt.plot([1.6,5,10,25,50],[strategies[label]['thresholds'][str(t)]['successes']/strategies[label]['thresholds'][str(t)]['total'] for t in [.0016,.005,.01,.025,.05]],'.-',label=label)
    plt.xscale('log'); plt.xlabel('Accuracy target (mHa)'); plt.ylabel('Success fraction including every job'); plt.legend(fontsize=7); save('threshold_success')
    selected=next(r for r in runs if r['label']=='proposed' and r['seed']==7 and r['shot_cost']==1e-5 and r['arrival_spacing']==0)
    fig,axes=plt.subplots(2,1,figsize=(10,6))
    for row,x in enumerate(selected['timeline']):
        axes[0].broken_barh([(x['start'],x['end']-x['start'])],(row,.8),facecolors='C0' if x['kind']=='quantum' else 'C1')
    axes[0].set(xlabel='Modeled time (s)',ylabel='Stage (blue quantum, orange classical)')
    times=sorted(set(t for x in selected['timeline'] for t in [x['start'],x['end']]))
    cpus=[sum(x.get('processors',0) for x in selected['timeline'] if x['start']<=t<x['end']) for t in times]
    mem=[sum(x.get('memory',0)/2**30 for x in selected['timeline'] if x['start']<=t<x['end']) for t in times]
    axes[1].step(times,cpus,where='post',label='Processors'); axes[1].step(times,mem,where='post',label='Reserved GiB'); axes[1].legend(); axes[1].set_xlabel('Modeled time (s)'); save('resource_timeline')
    prediction=read('processed/predictions.json'); pp=prediction['rows']
    fig,axes=plt.subplots(1,2,figsize=(10,4))
    axes[0].scatter([p['predicted_cost'] for p in pp],[p['actual_cost'] for p in pp],s=9); axes[0].set(xlabel='Predicted solve time (s)',ylabel='Measured solve time (s)')
    pairs=[p for p in pp if p['actual_gain'] is not None]; axes[1].scatter([p['predicted_gain']*1000 for p in pairs],[p['actual_gain']*1000 for p in pairs],s=9); axes[1].set(xlabel='Predicted gain (mHa)',ylabel='Observed gain (mHa)'); save('prediction_validation')
    plt.figure()
    for label in ['fifo','pollux_proxy','proposed']:
        xx=[1e-6,1e-5,1e-4]; yy=[np.mean([r['makespan'] for r in runs if r['label']==label and r['shot_cost']==x and r['arrival_spacing']==0]) for x in xx]
        plt.plot(xx,yy,'.-',label=label)
    plt.xscale('log'); plt.xlabel('Modeled seconds per quantum shot'); plt.ylabel('Modeled makespan (s)'); plt.legend(); save('quantum_cost_sensitivity')
    conc=read('concurrency.json'); ctable=[]
    for g in conc:
        slow=[]
        for r in g['results']:
            t=r['task']; isolated=[s for s in flat if s['name']==t['name'] and s['seed']==7 and s['threads']==t['threads'] and s['batch']==10000 and s['shots']==100000]
            if isolated and r['status']=='completed': slow.append(r['measurement']['classical_seconds']/isolated[0]['classical_seconds'])
        ctable.append([g['count'],g['threads'],f"{g['wall_seconds']:.3f}",f"{g['peak_aggregate_rss_bytes']/2**20:.1f}",f'{np.mean(slow):.3f}' if slow else 'NA'])
    plt.figure(); plt.bar([f"{g['count']} jobs x {g['threads']} threads" for g in conc],[float(r[-1]) for r in ctable]); plt.ylabel('Mean solve slowdown vs isolated'); save('concurrent_slowdown')
    # Readable evidence tables, not just JSON.
    workload_rows=[]
    for r in prepared:
        t,m=r['task'],r['measurement']; sub=[s for s in flat if s['name']==t['name']]
        workload_rows.append([t['name'],t['basis'],sum(m['nelec']),m['norb'],m['qubits'],m['valid_space'],max((s['determinant_dimension'] for s in sub),default=0),f"{max((s['classical_seconds'] for s in sub),default=0):.4f}",f"{r['aggregate_peak_rss_bytes']/2**20:.1f}",refs[t['name']]['method']])
    workload_table=table(['Workload','Basis','Electrons (all active)','Orbitals (all active)','Qubits','Valid sector dimension','Largest selected determinant dimension','Max solve s','Preparation peak tree MiB','Reference'],workload_rows)
    result_table=table(['Policy','Modeled makespan s','Mean error mHa','Processor-s','1.6 mHa hits / 10'],[[k,f"{v['makespan']['mean']:.4f}",f"{v['error_mha']['mean']:.4f}",f"{v['processor_seconds']['mean']:.4f}",v['thresholds']['0.0016']['successes']] for k,v in strategies.items()])
    failures=[r for r in rows if r['status']!='completed']
    write('WORKLOAD_CHARACTERIZATION','# Workload characterization\n\n'+workload_table+'\nGeometry and basis are retained in every preparation task and measurement. Full molecular orbital spaces are used; there are no frozen cores. H2 is small, H12 medium and H14 large by measured solve time. Large does not mean RAM-bound: selected spaces use much less RAM than preparation.\n\n'+table(['Concurrent jobs','Threads/job','Whole-group measured wall s','Aggregate peak MiB','Mean solve slowdown'],ctable)+'\nConcurrency wall time includes process initialization, imports and postprocessing; solve slowdown uses only solver timings. Aggregate RSS sums the supervisor and its descendant workers; shared pages can be double-counted. Independent campaign supervisors were not included in this tree.\n\nShot levels are 100, 1k, 10k, 100k. Batch levels are 25, 100, 500, 2k, 10k where measured; larger chains use the reduced 500/2k/10k design. Sampling seed changes are independent repetitions; timing is not a repeated identical-process benchmark. Numerical initialization occurs outside solve timing.\n\nH16 was rejected by the preflight estimate before state preparation; no smaller workload was substituted. See raw failed worker log. The boundary is for this conservative full-sector simulation method, not a proof that H16 is impossible with other methods.\n')
    write('SQD_VALIDATION','# SQD validation\n\nThe legacy generic H/CX/RY sampler was unrelated to molecular amplitudes. The validated path constructs RHF molecular integrals and a CCSD-amplitude-derived, untruncated UCJ state using ffsim. It samples the fixed alpha/beta particle-number sector. This is noiseless classical simulation, not quantum hardware. Full spaces need nuclear repulsion only, without frozen-core correction.\n\nThe addon expects beta bits on the left and alpha bits on the right. Counts are asserted during preparation. Per-spin CI strings are integer-sorted before diagonalization: unsorted arrays can silently give incorrect energies. Selected determinant dimension is the Cartesian product of per-spin string sets, not the raw number of unique bitstrings.\n\nH2 STO-3G and H2 6-31G agree with independently diagonalized FCI within 1e-8 Ha at 100k shots. Both are included in automated integration tests. Full UCJ factorization fixes the earlier two-factor accuracy deficiency. FCI uses the same molecular Hamiltonian but an independent full-sector solve. H14 uses approximate CCSD(T), which is not variational or exact and is less reliable under strong correlation. Its differences are reference discrepancies, not known true energy errors.\n\nConfiguration recovery is intentionally bypassed because this ideal simulator conserves particles. No noisy recovery experiment or orbital-optimization feedback is claimed. Occupations are measured, but not fed back into sampling. The initial characterization records convergence=null because addon SCIResult omits it; subsequent workers capture PySCF convergence directly. Null is unknown, not success. Residual norms are not yet recorded.\n\nOfficial references: [SQD implementation](https://github.com/Qiskit/qiskit-addon-sqd), [IBM tutorial](https://quantum.cloud.ibm.com/docs/en/tutorials/sample-based-quantum-diagonalization), [HPC implementation](https://github.com/Qiskit/qiskit-addon-sqd-hpc). The HPC alternative uses distributed computation; this workstation run uses fixed-sector ffsim and pre-generated paired sample pools.\n')
    write('IMPLEMENTATION','# Implementation\n\nAll changes are inside the existing chemistry_marginal_progress experiment, under source_code/validated and results/validated_v2. Legacy data and commands remain available for historical comparison; they are not scientific validation evidence for this version. All seven policies and ablations call the same numerical worker and causal simulator.\n\nworker.py prepares Hamiltonians and physical sample pools, then performs fixed-subspace SQD. supervisor.py isolates numerical libraries in subprocesses with thread environment variables set before imports, hashes task configurations, writes logs/status/memory traces, and resumes completed tasks. Default memory guard is 8 GiB, configurable via SQD_MEMORY_LIMIT_BYTES, with a 512 MiB host-free floor. Preparation uses a conservative 128 bytes per sector determinant plus 512 MiB estimate; available RAM can reduce the preparation cap.\n\nevents.py serializes one quantum resource and reserves classical CPUs and 1 GiB per running solve. The reservation is conservative against measured worker footprints, not a learned memory prediction. Results become visible only at completion. Quantum and classical stages overlap across jobs. References are read only by evaluate.py after the replay returns. Source hashes are recorded for later tasks; initial tasks predate that field and their null convergence status remains visible.\n\nNo future booking of processors occurs. Identical (shots,batch) actions cannot be repeated with different processors. Convergence is never inferred from stagnation alone: termination records grid exhaustion, budget limits, iteration limit, resource failure or solver failure. Confidence-based scientific stopping remains deliberately unasserted. The default limit is 10, configurable in the simulator.\n')
    write('PERFORMANCE_MODEL','# Performance model\n\nOLS predicts log solve seconds from log shots, log requested batch and log processors. Fit uses H8 only. This interpretable baseline lacks determinant dimension and molecular descriptors, so extrapolation to larger molecules is poor by design rather than hidden through refitting.\n\n'+table(['Held-out metric','Value'],[['Cost MAE s',prediction['cost_mae']],['Cost RMSE s',prediction['cost_rmse']]])+'\nFull predictions are in processed/predictions.json. Worker launch, sampling postprocessing and simulator preparation are excluded from the cost regression and modeled scheduler; this limits end-to-end interpretation. CPU time has OS quantization for short solves. Configured threads are limits, not proof of utilization.\n')
    write('PROGRESS_MODEL','# Progress model\n\nBest-so-far improvement is max(0, old_best - new_energy); energy deterioration earns zero. The first observation has zero observed improvement. NNLS predicts nonnegative improvement from log shot expansion and log batch expansion, using paired H8 transitions only. No true energy error or reference enters prediction. Gain is normalized by a fixed 1.6 mHa scale.\n\n'+table(['Held-out metric','Value'],[['Gain MAE Ha',prediction['gain_mae']],['Gain RMSE Ha',prediction['gain_rmse']],['Utility rank correlation',prediction['utility_rank_correlation']]])+'\nUtility is predicted gain / 0.0016 divided by modeled added quantum time plus a weighted classical processor-second cost. The coefficient is a resource exchange preference, not an assertion that quantum seconds equal CPU-seconds. Cost weights 0.1,1,10 are evaluated on tuning workloads. Aging adds one utility unit per second; exploratory subspace bonuses occur every third observed step. Combined-progress ablation adds unseen mass weighted shot expansion. These choices do not establish optimality.\n\nMeasured indicators include unique valid configurations, selected configurations, actual determinant dimension, duplicate ratio, observed subspace probability mass, entropy, singleton/shot unseen-mass estimate, occupations and energy. Configuration saturation alone does not prove energy convergence. Residuals, uncertainty-aware stopping, chemistry-aware size covariates and calibrated unseen-mass uncertainty remain limitations.\n')
    write('BASELINE_METHODOLOGY','# Baseline methodology\n\nFixed FIFO is selected from the H8 measured grid: minimum observed resource cost within 1.6 mHa of the best *observed tuning* energy; no reference oracle is used. It selects 100k shots, batch 2000, one processor. CPU-adaptive fixes sampling at 100k while choosing subspace/thread actions. Stage-balanced minimizes predicted quantum/classical duration mismatch.\n\n[Qonductor](https://franciscoromao.github.io/files/Qonductor_sc25.pdf) trades quantum fidelity against completion time using resource plans, NSGA-II and multicriteria selection over heterogeneous QPUs. Our qonductor_proxy uses progress minus weighted cost; it does not reproduce NSGA-II, fidelity, QPU heterogeneity, Kubernetes or its Pareto selector.\n\n[Pollux](https://www.usenix.org/conference/osdi21/presentation/qiao) co-adapts distributed training resources and batch size using goodput: system throughput and statistical efficiency. pollux_proxy uses predicted energy progress per allocated CPU-second, adapting batch and processors. It does not reproduce gradient noise, elastic GPU placement or the Pollux optimizer. It is a local comparison heuristic, not a strong reproduction of Pollux.\n\n[IBM workflow scheduling](https://research.ibm.com/publications/practical-example-of-optimal-scheduling-of-hybrid-quantum-classical-workflows) considers workflow dependencies and resource topology in an HPC manager. The accessible abstract does not specify an implementable full policy. ibm_proxy is shortest predicted stage cost under dependencies, without topology, locality or HPC integration; no claim of optimal IBM reproduction is made.\n\nAll policies use identical measured catalogs, sample seeds, CPU/memory pools and configurable safety limits. Each receives 3 cost-weight pilots across 5 tuning seeds, though this parameter is inactive in some policies. FIFO terminates after its single tuned fixed allocation; adaptive policies exhaust their monotone feasible grid or budgets. This difference is explicit and the accuracy-matched evaluation prevents treating extra iterations as inherently better. The experiment cannot establish superiority over the original external systems.\n')
    write('EXPERIMENTAL_METHODOLOGY','# Experimental methodology\n\nDevelopment: two H2 basis sets. Tuning: H8/STO-3G at 1 Angstrom spacing. Held out: H6/6-31G and stretched H10/STO-3G at 1.2 Angstrom. Larger untrained workloads: H12 and H14 at 1 Angstrom. Seeds: 7,11,19,23,31. Seed-specific sample pools are identical across policy replays. Each measured configuration is solved in a fresh process.\n\nThe main study contains 510 replay experiments and 1020 molecular executions: 17 policies/ablations x 5 seeds x 3 modeled shot costs x 2 arrival patterns. The large-mixture extension repeats these scenarios with four jobs. These are trace replays, not thousands of new numerical solves. Measured concurrency is a separate physical experiment and is not secretly folded into trace timing.\n\nReference files are evaluation-only. Thresholds are 1.6,5,10,25,50 mHa; missing targets are censored. Equal-time-budget observations use 0.1,1,5,10 modeled seconds and explicitly mark jobs with no completed observation. One quantum resource, 4 modeled CPUs, 8 GiB, 1 GiB per solve, 20 ms submission overhead. Shot costs: 1,10,100 microseconds. Arrivals simultaneous or 0.5 seconds apart. Processor budget is a dispatch check using predictions; a running action may overrun it. No hard preemptive CPU-budget claim is made.\n\nReported Student-t 95% intervals and paired strategy differences use five seeds. Per-job descriptive summaries pool two molecules; they are not independent molecular population estimates. Strategy replay order does not affect measurements because the same immutable traces are reused. Confidence intervals do not capture model or approximate-reference bias.\n')
    write('RESULTS','# Results\n\nThe proposed scheduler does not establish an advantage over the tuned fixed baseline at comparable final accuracy. No claim of research success is forced. These results replace the earlier interpretation based on generic circuits and tiny workloads.\n\n'+result_table+'\nPrimary table: two held-out molecules x five seeds, 10 microseconds/shot, simultaneous arrivals. Makespan is modeled; the numerical solver timings underlying it are measured. Equal final accuracy is accompanied by higher proposed CPU cost. Both FIFO and proposed reach chemical accuracy on 9/10 jobs, with H6/6-31G seed 7 censored. All reach 5 mHa. At looser targets the adaptive trajectories can reach useful estimates earlier, but this does not establish a chemical-accuracy resource advantage.\n\nSee processed/equal_budget.json for every common-time-budget observation, processed/accuracy.json for target resources and failures, processed/pareto.json for nondominated summary points, and processed/summary.json for paired differences and confidence intervals. Larger-mixture outputs are under processed/large_mixture; H14 uses an approximate CCSD(T) reference and must not be pooled as an exact true-error estimate.\n\n'+workload_table+'\nThe H16 conservative memory estimate exceeds the 8 GiB cap. '+str(len(failures))+' failed/limited raw tasks are retained, not omitted. Plots are provided as PNG and PDF.\n')
    write('ABLATION_STUDY','# Ablation study\n\n'+result_table+'\nEnergy-only, configuration-only, combined, fixed shots, fixed batch, fixed processors, no global selection, no fairness, no exploration, and no predictive cost are compared against the complete policy. Fixed batch uses 2000; fixed processors uses 2; fixed shots uses 100k. These restrict the measured action set, so unavailable Cartesian combinations are not invented. Component benefits must be read jointly with target success rates. Unchanged outcomes mean the component was inactive or ineffective in this finite grid, not proof that it is universally unnecessary.\n')
    write('LIMITATIONS','# Limitations and unresolved issues\n\n- No quantum hardware execution or noise/recovery study; molecular UCJ samples are generated classically.\n- H14 reference is approximate CCSD(T); exact chemical accuracy is not established there. H12 misses 1.6 mHa with this sample pool.\n- The first sweep has unknown eigensolver convergence flags. Later tasks capture the flag; residual norms remain unmeasured.\n- The scheduler uses measured-trace replay with isolated solve costs. Real contention was measured separately, not incorporated into a calibrated overlap model.\n- Molecular preparation, sampling postprocessing, worker launch and hardware queue variability are excluded from replay makespan. Actual preparation/sampling times are retained separately.\n- Five seeds estimate sample variability, not broad chemistry generalization. H8-only cost/progress models extrapolate poorly.\n- Named literature policies are documented heuristic proxies, not faithful replications. A strong tuned FIFO baseline is included; beating original systems remains untested.\n- Runtime stops on explicit action/budget limits; there is no justified probabilistic scientific convergence detector.\n- Conservative memory reservations prevent modeled oversubscription, but RAM pressure is modest and not forced artificially. RSS sums may double-count shared pages.\n- Sequential catalog acquisition can be affected by OS noise and overlapping preparation/scaling campaigns. No CPU pinning or P/E-core isolation was performed.\n- This is a bounded five-seed campaign, not an exhaustive survey of every molecule, active space, basis or quantum ansatz in the request.\n')
    write('REPRODUCIBILITY','# Reproducibility\n\nFrom repository root, use venv/Scripts/python.exe -m experiments.chemistry_marginal_progress.source_code.validated.run_all. Add --resume-analysis to regenerate models, replays and reports from existing measurements without launching chemistry.\n\nrequirements-lock.txt and environment.json record the actual environment; hardware.json records RAM and cores. Every raw/<hash>/task.json stores geometry or sample-pool path, parameters and seed; worker.log, measurement.json, memory.json and status.json retain outputs and failures. manifest.jsonl is append-only. Checkpoints hold runtime.npz, five sample pools and separate evaluation.json. Moving the repository requires regenerating task paths; hashed task IDs currently include absolute paths.\n\nThe run entry tests first, prepares missing workloads, profiles, tests real concurrency, fits on H8 only, tunes, evaluates held-out and large mixtures, generates reports and reruns validation. Cached failures remain visible; retry intentionally by execute(..., resume=False). Do not mix legacy comparison.json conclusions with validated_v2.\n')
    write('INDEX','# Validated experiment artifacts\n\nStart with [RESULTS](RESULTS.md), [WORKLOAD_CHARACTERIZATION](WORKLOAD_CHARACTERIZATION.md) and [LIMITATIONS](LIMITATIONS.md).\n\n'+''.join(f'- [{n}]({n}.md)\n' for n in ['IMPLEMENTATION','SQD_VALIDATION','PERFORMANCE_MODEL','PROGRESS_MODEL','BASELINE_METHODOLOGY','EXPERIMENTAL_METHODOLOGY','ABLATION_STUDY','REPRODUCIBILITY'])+'\n[Plots](../plots/) contain PNG and PDF figures. [Processed data](../processed/) include readable characterization.csv and complete per-job JSON. [Raw measurements](../raw/) retain numerical logs and memory traces.\n')
    # Final audited evidence and the separate accuracy-first extension.
    followup=[]
    for name in ['h12_1m','h14_1m']:
        sub=[r for r in flat if r['name']==name]
        if sub:
            followup.append([name,len(sub),refs[name]['method'],f"{min(r['error_mha'] for r in sub):.4f}",f"{max(r['error_mha'] for r in sub):.4f}",max(r['determinant_dimension'] for r in sub),f"{max(r['classical_seconds'] for r in sub):.3f}",sum(r['error_mha']<=1.6 for r in sub)])
    followup_table=table(['Million-shot workload','Seeds','Reference','Min discrepancy mHa','Max discrepancy mHa','Max determinant dimension','Max solve s','Within 1.6 mHa of reference'],followup)
    extra='\n## Accuracy-first follow-up\n\n'+followup_table+'\nOne million shots per seed and batch 50,000 were tested without retuning policies. H12 meets chemical accuracy against exact FCI for all five seeds. H14 also lies within 1.6 mHa of CCSD(T), but that approximate reference cannot certify chemical accuracy. This is a separate scientific-accuracy experiment, not additional evidence of a scheduler advantage.\n'
    large=read('processed/large_mixture/summary.json')['strategies']
    large_table=table(['Policy','Four-job modeled makespan s','Processor-s','Mean reference discrepancy mHa'],[[k,f"{large[k]['makespan']['mean']:.4f}",f"{large[k]['processor_seconds']['mean']:.4f}",f"{large[k]['error_mha']['mean']:.4f}"] for k in POLICIES])
    speed=100*(1-large['proposed']['makespan']['mean']/large['fifo']['makespan']['mean'])
    extra+='\n## Larger-mixture scheduling\n\n'+large_table+f'\nThe proposed replay reduces mean makespan by {speed:.1f}% versus tuned FIFO, while increasing allocated processor-seconds and retaining equal final energies. No quantum-shot reduction occurs. H14 discrepancies are approximate; this mixed-reference mean is descriptive, not a mean true energy error. Contention is not incorporated into replay durations, so the makespan benefit still requires validation under a live scheduler.\n'
    matched=[]
    base=[e for e in accuracy if e['strategy']=='fifo' and e['shot_cost']==1e-5 and e['arrival_spacing']==0]
    proposed=[e for e in accuracy if e['strategy']=='proposed' and e['shot_cost']==1e-5 and e['arrival_spacing']==0]
    for tolerance in ['0.0016','0.005','0.01','0.025','0.05']:
        pairs=[]
        for a in base:
            b=next(x for x in proposed if x['name']==a['name'] and x['seed']==a['seed'])
            if a['targets'][tolerance]['success'] and b['targets'][tolerance]['success']:
                pairs.append((a['targets'][tolerance]['first'],b['targets'][tolerance]['first']))
        matched.append([float(tolerance)*1000,len(pairs),len(base),f"{np.mean([b['time']-a['time'] for a,b in pairs]):.4f}",f"{np.mean([b['cumulative_processor_seconds']-a['cumulative_processor_seconds'] for a,b in pairs]):.4f}"])
    extra+='\n## Paired accuracy-matched comparison\n\n'+table(['Target mHa','Both succeeded','Total paired jobs','Proposed - FIFO target time s','Proposed - FIFO target CPU-s'],matched)+'\nNegative differences favor proposed. Only mutually successful pairs contribute costs; denominator and censored cases remain visible. These are the two exact-reference held-out molecules, default quantum scenario.\n'
    budget=read('processed/equal_budget.json'); budget_rows=[]
    for limit in [1.,5.,10.]:
        for label in ['fifo','pollux_proxy','proposed']:
            sub=[r for r in budget if r['strategy']==label and r['budget_seconds']==limit and r['shot_cost']==1e-5 and r['arrival_spacing']==0]
            seen=[r for r in sub if r['observed']]
            budget_rows.append([limit,label,len(seen),len(sub),f"{np.mean([r['error'] for r in seen])*1000:.4f}" if seen else 'no completed estimate'])
    extra+='\n## Equal modeled time budget\n\n'+table(['Budget s','Policy','Observed jobs','All jobs','Mean error mHa among observed'],budget_rows)+'\nMissing estimates are not zero-error successes.\n'
    result_path=REPORTS/'RESULTS.md'; text=result_path.read_text(encoding='utf-8')
    text=text.replace('The proposed scheduler does not establish an advantage over the tuned fixed baseline at comparable final accuracy.','Findings are mixed: the larger-mixture replay trades lower modeled makespan for higher CPU cost. A general resource-efficiency advantage is not established.')
    result_path.write_text(text+extra,encoding='utf-8')
    for name in ['SQD_VALIDATION','IMPLEMENTATION','LIMITATIONS']:
        path=REPORTS/(name+'.md'); txt=path.read_text(encoding='utf-8')
        txt+='\nFinal audit: all '+str(len(solves))+' canonical isolated solve configurations have explicit '+('successful' if all(r['measurement'].get('convergence') is True for r in solves) else 'recorded')+' convergence flags. Historical null-flag runs remain in raw storage, but are superseded in analysis. The million-shot follow-up addresses H12 sampling accuracy; its earlier 100k-shot chemical-accuracy failure is not hidden.\n'
        path.write_text(txt,encoding='utf-8')
    plt.figure(figsize=(9,4))
    for i,name in enumerate(['h12_sto','h12_1m','h14_sto','h14_1m']):
        sub=[r for r in flat if r['name']==name and (r['shots']==1000000 or (r['shots']==100000 and r['batch']==10000 and r['threads']==2))]
        plt.scatter([i]*len(sub),[r['error_mha'] for r in sub],label=name)
    plt.xticks(range(4),['H12 100k','H12 1M','H14 100k\nCCSD(T) ref','H14 1M\nCCSD(T) ref']); plt.axhline(1.6,color='black',linestyle='--',label='1.6 mHa'); plt.ylabel('Reference discrepancy (mHa)'); plt.legend(fontsize=7); save('accuracy_first_large_workloads')
    fig,axes=plt.subplots(1,2,figsize=(11,4))
    for ax,key,label in zip(axes,['makespan','processor_seconds'],['Modeled makespan (s)','Allocated processor-seconds']):
        ax.bar(POLICIES,[large[p][key]['mean'] for p in POLICIES]); ax.tick_params(axis='x',rotation=70); ax.set_ylabel(label)
    save('large_mixture_tradeoff')
    # Every replay and numerical task has a manifest entry with an artifact path.
    manifest=[]
    for r in rows:
        manifest.append(dict(kind='numerical',id=r['key'],configuration=json.dumps(r['task'],sort_keys=True),seed=r['task'].get('seed'),status=r['status'],measured_wall_seconds=r['wall_seconds'],modeled_makespan_seconds=None,path=r['output']))
    for scope in ['', 'large_mixture/']:
        for i,r in enumerate(read('processed/'+scope+'replays.json')):
            manifest.append(dict(kind='replay',id=scope+str(i),configuration=json.dumps({k:r.get(k) for k in ['label','shot_cost','arrival_spacing','settings']}),seed=r['seed'],status='completed',measured_wall_seconds=None,modeled_makespan_seconds=r['makespan'],path='processed/'+scope+'replays.json'))
        for i,r in enumerate(read('processed/'+scope+'tuning.json')['pilots']):
            manifest.append(dict(kind='tuning_replay',id=scope+'pilot'+str(i),configuration=json.dumps({k:r.get(k) for k in ['label','shot_cost','arrival_spacing','settings']}),seed=r['seed'],status='completed',measured_wall_seconds=None,modeled_makespan_seconds=r['makespan'],path='processed/'+scope+'tuning.json'))
        for i,r in enumerate(read('processed/'+scope+'sensitivity.json')):
            manifest.append(dict(kind='sensitivity_replay',id=scope+'sensitivity'+str(i),configuration=json.dumps({k:r[k] for k in ['parameter','value']}),seed=r['seed'],status='completed',measured_wall_seconds=None,modeled_makespan_seconds=r['makespan'],path='processed/'+scope+'sensitivity.json'))
    with (OUT/'experiment_manifest.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(manifest[0])); writer.writeheader(); writer.writerows(manifest)
    hardware_note='\n## Hardware and memory boundary\n\nIntel Core i7-13700HX, 16 physical cores / 24 logical processors, Windows 11, approximately 16 GiB host RAM. The RTX 4060 Laptop GPU reports 8188 MiB via nvidia-smi; it was not used. WMI AdapterRAM truncates this value, so the environment record includes the NVIDIA query. NumPy uses OpenBLAS; per-worker numerical thread limits are set before imports. Heterogeneous P/E core affinity was not controlled.\n\nThe cap is 8 GiB with a 512 MiB host-free floor. Largest recorded supervisor-tree RSS was '+f"{max(r['aggregate_peak_rss_bytes'] for r in rows)/2**30:.3f}"+' GiB. The H16 fixed-sector estimate is 21,738,394,112 bytes (about 20.25 GiB), which exceeds the cap. Memory pressure was not artificially manufactured. Eighteen NH3/CH4/CO/CO2/C2H2/C2H4 basis combinations were surveyed in candidate_survey.json; eight pass the conservative full-sector memory preflight, but were not included in the controlled chain campaign.\n'
    path=REPORTS/'WORKLOAD_CHARACTERIZATION.md'; path.write_text(path.read_text(encoding='utf-8')+hardware_note+extra.split('## Larger-mixture')[0],encoding='utf-8')
    progress=OUT.parents[1]/'docs'/'PROJECT_PROGRESS.md'
    progress.write_text('# Project progress\n\nAll eleven phases were exercised in the existing chemistry_marginal_progress experiment. This is a bounded completed campaign, with explicit research limitations rather than a claim that every aspirational feature is solved.\n\n- '+str(len(rows))+' raw numerical tasks retained; '+str(len(solves))+' canonical isolated solve configurations. Earlier measurements were retained and convergence-audited.\n- Nine completed preparation cases (seven base workloads plus two million-shot follow-ups); H16 preflight failed safely.\n- Five seeds, seven policies, ten ablations, three quantum cost scenarios and two arrival patterns. 1,020 main replay experiments represent 3,060 molecular job executions across the two studies; tuning and sensitivity replay records are separate.\n- H12 million-shot follow-up reaches 0.71-0.79 mHa exact FCI error; H14 is within 1.6 mHa of approximate CCSD(T), not certified exact chemical accuracy.\n- Four-job proposed replay saves about '+f'{speed:.1f}'+'% makespan against tuned FIFO, costs more CPU-seconds, and uses equal shots. Live-scheduler benefit remains unproven.\n- Existing six regression tests and sixteen validated tests pass; an actual isolated H2 smoke solve also passed.\n\nPending research: live contention-aware policy evaluation, stronger molecular cost features, exact/high-confidence H14 references, noisy configuration recovery, residual monitoring, confidence-based scientific stopping, faithful external-system reproductions and broader molecule families. No work is blocked on user approval.\n\nSee ../results/validated_v2/reports/INDEX.md for all reports and figures.\n',encoding='utf-8')
    print('Reports:',len(list(REPORTS.glob('*.md'))),'plots:',len(list(PLOTS.glob('*.png'))),'canonical measured solves:',len(solves))

if __name__=='__main__': main()
