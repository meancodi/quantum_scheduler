"""Causal trace-driven scheduling. Measurement outcomes appear only at completion."""
import heapq
import math
import time
from dataclasses import dataclass, field
from .metrics import best_update
from .models import predict
from .strategies import SCORERS

@dataclass
class RuntimeJob:
    name: str
    arrival: float
    actions: tuple
    history: list=field(default_factory=list)
    tried: set=field(default_factory=set)
    best: float=math.inf
    state: str='unarrived'
    shots: int=0
    cpu_seconds: float=0.
    waiting_since: float=0.
    reason: str|None=None

def simulate(specs, executor, model, policy='proposed', cpus=4, memory=8*1024**3,
             shot_cost=.00001, overhead=.001, max_iterations=10, cpu_budget=60,
             fairness=True, exploration=True, global_selection=True, weight=1., cost_weight=1., progress_weight=0.):
    jobs=[RuntimeJob(*s) for s in specs]; events=[]; serial=0; now=0.; free=cpus; mem=memory; qfree=True
    logs=[]; decision_seconds=0.
    def push(at,kind,index,payload=None):
        nonlocal serial
        serial+=1; heapq.heappush(events,(at,serial,kind,index,payload))
    for i,j in enumerate(jobs): push(j.arrival,'arrival',i)
    def candidates(index):
        j=jobs[index]; result=[]
        for a in j.actions:
            if a in j.tried or a[0]<j.shots or a[2]>cpus: continue
            if any(a[:2]==old[:2] for old in j.tried): continue
            if j.history and a[1]<j.history[-1]['batch']: continue
            if j.history and a[0]==j.shots:
                last=j.history[-1]
                if last.get('selected',0)>0 and last['selected']>=last.get('unique',math.inf): continue
            gain,cost=predict(model,(j.shots,j.history[-1]['batch']) if j.history else None,a)
            if j.cpu_seconds+a[2]*cost>cpu_budget: continue
            additional=a[0]-j.shots
            denominator=additional*shot_cost+(overhead if additional else 0)+cost_weight*a[2]*cost
            discovery=(j.history[-1]['unseen_mass'] if j.history else 1.)*math.log1p(additional/max(j.shots,100))
            score=SCORERS.get(policy,SCORERS['proposed'])(a,additional,gain,cost,denominator,weight,shot_cost)
            score+=progress_weight*discovery/max(denominator,1e-9)
            if policy=='configuration_only': score=math.log1p(additional)/max(denominator,1e-9)
            if policy=='energy_only' and j.history: score=j.history[-1]['improvement']/max(denominator,1e-9)
            if policy=='cpu_adaptive' and additional not in (0,100000-j.shots): continue
            age=max(0,now-j.waiting_since)
            if fairness: score+=age  # One utility unit per second of waiting; swept in reports.
            if exploration and len(j.history)%3==2: score+=math.log1p(a[1])*.01
            result.append((score,index,a,gain,cost))
        return result
    while events or any(j.state in ('ready','classical_wait') for j in jobs):
        # All observations from events at this timestamp become visible together.
        while events and events[0][0]<=now:
            _,_,kind,i,payload=heapq.heappop(events); j=jobs[i]
            if kind=='arrival': j.state='ready'; j.waiting_since=now
            elif kind=='quantum_done':
                qfree=True; j.state='classical_wait'; j.pending=(*payload,now)
            elif kind=='classical_done':
                a,gain,cost,m,start,reservation,decision_time,classical_ready=payload
                free+=a[2]; mem+=reservation
                if m.get('convergence') is False:
                    j.state='done'; j.reason='solver_unconverged'; continue
                j.best,improvement=best_update(j.best,m['energy'])
                j.shots=a[0]; j.cpu_seconds+=a[2]*m['classical_seconds']
                obs=dict(m,shots=a[0],batch=a[1],processors=a[2],best_energy=j.best,improvement=improvement,
                         time=now,start=start,predicted_gain=gain,predicted_seconds=cost,
                         cumulative_processor_seconds=j.cpu_seconds,queue_wait=start-classical_ready,
                         scheduler_wait=decision_time-j.waiting_since)
                j.history.append(obs); j.waiting_since=now
                if len(j.history)>=max_iterations: j.state='done'; j.reason='iteration_budget'
                elif j.cpu_seconds>=cpu_budget: j.state='done'; j.reason='processor_budget'
                else: j.state='ready'
        tick=time.perf_counter()
        # Start queued classical work only when resources are free now.
        for i,j in enumerate(jobs):
            if j.state!='classical_wait': continue
            a,gain,cost,decision_time,classical_ready=j.pending
            reservation=1024**3  # Conservative measured-worker reservation, one GiB per action.
            if a[2]>free or reservation>mem: continue
            measured=executor(j.name,a)  # Future result stays in completion payload.
            free-=a[2]; mem-=reservation; j.state='running'
            push(now+measured['classical_seconds'],'classical_done',i,(a,gain,cost,measured,now,reservation,decision_time,classical_ready))
            logs.append(dict(kind='classical',job=j.name,start=now,end=now+measured['classical_seconds'],processors=a[2],memory=reservation))
        available=[]
        for i,j in enumerate(jobs):
            if j.state!='ready': continue
            options=candidates(i)
            if not options: j.state='done'; j.reason='action_grid_exhausted'; continue
            available.extend(options)
        if policy=='fifo' or not global_selection:
            if available:
                first=min(x[1] for x in available); available=[x for x in available if x[1]==first]
        feasible=[x for x in available if x[2][0]==jobs[x[1]].shots or qfree]
        if feasible:
            score,i,a,gain,cost=max(feasible,key=lambda x:x[0]); j=jobs[i]; j.tried.add(a)
            payload=(a,gain,cost,now)
            delta=a[0]-j.shots
            if delta:
                qfree=False; j.state='quantum'; duration=overhead+delta*shot_cost
                push(now+duration,'quantum_done',i,payload)
                logs.append(dict(kind='quantum',job=j.name,start=now,end=now+duration,shots=delta))
            else: j.state='classical_wait'; j.pending=(*payload,now)
            decision_seconds+=time.perf_counter()-tick
            continue
        decision_seconds+=time.perf_counter()-tick
        if events: now=events[0][0]
        elif any(j.state=='classical_wait' for j in jobs):
            for j in jobs:
                if j.state=='classical_wait': j.state='done'; j.reason='insufficient_resources'
    return dict(policy=policy,makespan=now,decision_seconds=decision_seconds,timeline=logs,
                jobs=[dict(name=j.name,arrival=j.arrival,history=j.history,reason=j.reason) for j in jobs])
