import argparse
import json
import platform
from pathlib import Path
import psutil
from .supervisor import execute, OUT

def chain(n, spacing): return '; '.join(f'H 0 0 {i*spacing}' for i in range(n))

WORKLOADS = [
    ('h2_sto','development',chain(2,.74),'sto-3g'),
    ('h2_631','development',chain(2,.74),'6-31g'),
    ('h8_sto','tuning',chain(8,1.0),'sto-3g'),
    ('h6_631','held_out',chain(6,1.0),'6-31g'),
    ('h10_sto','held_out',chain(10,1.2),'sto-3g'),
    ('h12_sto','scaling',chain(12,1.0),'sto-3g'),
    ('h14_sto','scaling',chain(14,1.0),'sto-3g'),
]

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--phase',choices=['prepare','characterize'],required=True)
    parser.add_argument('--names',nargs='*'); args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'hardware.json').write_text(json.dumps(dict(platform=platform.platform(),physical=psutil.cpu_count(logical=False),logical=psutil.cpu_count(),ram=psutil.virtual_memory()._asdict()),indent=2))
    for name,split,geometry,basis in WORKLOADS:
        if args.names and name not in args.names: continue
        cache=OUT/'checkpoints'/name
        if args.phase=='prepare':
            completed=[json.loads(p.read_text()) for p in (OUT/'raw').glob('*/status.json')]
            if any(r['status']=='completed' and r['task']['operation']=='prepare' and r['task']['name']==name for r in completed):
                if all((cache/f'samples_{s}.npy').exists() for s in [7,11,19,23,31]) and (cache/'evaluation.json').exists(): continue
            execute(dict(operation='prepare',name=name,split=split,geometry=geometry,basis=basis,cache=str(cache),threads=2,
                         memory_bytes=min(8*1024**3,int(psutil.virtual_memory().available*.85))),timeout=600)
        else:
            if not (cache/'runtime.npz').exists(): continue
            configs=set([(shots,500,2) for shots in [100,1000,10000,100000]]+
                        [(100000,b,2) for b in [25,100,500,2000,10000]]+
                        [(100000,2000,p) for p in [1,2,4,8]])
            for seed in [7,11,19,23,31]:
                for shots,batch,p in sorted(configs):
                    execute(dict(operation='solve',name=name,split=split,cache=str(cache),seed=seed,shots=shots,batch=batch,threads=p),timeout=120)

if __name__=='__main__': main()
