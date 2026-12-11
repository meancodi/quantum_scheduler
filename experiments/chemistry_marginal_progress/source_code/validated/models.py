import json
import math
import numpy as np
from scipy.optimize import nnls
from .supervisor import OUT

def load_rows():
    return [json.loads(p.read_text()) for p in (OUT/'raw').glob('*/status.json')]

def load_solves():
    """Canonical isolated measurements; explicit audits supersede unknown flags."""
    result={}
    rows=sorted(load_rows(),key=lambda r:(bool(r['task'].get('audit')),r['key']))
    splits={r['task']['name']:r['task']['split'] for r in rows
            if r['task'].get('split') in ('development','tuning','held_out','scaling','accuracy_followup')}
    for r in rows:
        t=r['task']
        if r['status']!='completed' or t['operation']!='solve' or t.get('split')=='concurrency': continue
        if not t.get('split') and t['name'] in splits:
            r=dict(r,task=dict(t,split=splits[t['name']])); t=r['task']
        key=tuple(t.get(k) for k in ['name','seed','shots','batch','threads'])
        result[key]=r
    return list(result.values())

def fit():
    rows=[r for r in load_solves() if r['task'].get('split')=='tuning' and r['measurement'].get('convergence') is not False]
    if not rows: raise RuntimeError('No tuning characterization data')
    # Interpretable log-linear cost fit; only tuning molecule measurements.
    x=[]; y=[]; transitions=[]
    for r in rows:
        t=r['task']; m=r['measurement']
        x.append([1,math.log(t['shots']),math.log(t['batch']),math.log(t['threads'])])
        y.append(math.log(m['classical_seconds']))
    beta=np.linalg.lstsq(x,y,rcond=None)[0]
    for a in rows:
        for b in rows:
            ta,tb=a['task'],b['task']
            if ta['seed']!=tb['seed'] or ta['threads']!=tb['threads']: continue
            if tb['shots']<ta['shots'] or tb['batch']<ta['batch']: continue
            if tb['shots']==ta['shots'] and tb['batch']==ta['batch']: continue
            features=[math.log(tb['shots']/ta['shots']), math.log(tb['batch']/ta['batch'])]
            transitions.append((features,max(0,a['measurement']['energy']-b['measurement']['energy'])))
    gain=nnls(np.array([t[0] for t in transitions]),np.array([t[1] for t in transitions]))[0]
    model=dict(cost_beta=beta.tolist(),gain_beta=gain.tolist(),training_workloads=['h8_sto'],training_rows=len(rows),energy_scale_hartree=.0016)
    (OUT/'models.json').write_text(json.dumps(model,indent=2))
    return model

def predict(model, previous, action):
    shots,batch,p=action
    cost=math.exp(sum(a*b for a,b in zip(model['cost_beta'],[1,math.log(shots),math.log(batch),math.log(p)])))
    oldshots,oldbatch=previous or (100,25)
    gain=sum(a*b for a,b in zip(model['gain_beta'],[max(0,math.log(shots/oldshots)),max(0,math.log(batch/oldbatch))]))
    return gain,cost
