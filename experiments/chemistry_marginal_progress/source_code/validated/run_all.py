"""One-command validated campaign inside the existing experiment."""
import argparse
import subprocess
import sys
from .supervisor import OUT, execute
from .campaign import chain

PREFIX='experiments.chemistry_marginal_progress.source_code.validated.'
def module(name,*args): subprocess.run([sys.executable,'-m',PREFIX+name,*args],check=True)

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--resume-analysis',action='store_true'); args=parser.parse_args()
    subprocess.run([sys.executable,'-m','unittest',PREFIX+'test_events'],check=True)
    if not args.resume_analysis:
        module('campaign','--phase','prepare')
        for name in ['h2_sto','h2_631']:
            execute(dict(operation='solve',name=name,split='development',cache=str(OUT/'checkpoints'/name),seed=7,shots=100000,batch=10000,threads=2))
        subprocess.run([sys.executable,'-m','unittest',PREFIX+'test_validation'],check=True)
        module('campaign','--phase','characterize','--names','h8_sto','h6_631','h10_sto')
        for name in ['h12_sto','h14_sto']:
            for seed in [7,11,19,23,31]:
                configs=[(100000,b,2) for b in [500,2000,10000]]+[(s,500,2) for s in [100,1000,10000]]+[(100000,2000,p) for p in [1,4]]
                if seed==7: configs += [(100000,10000,p) for p in [1,4,8]]
                for shots,batch,p in configs:
                    execute(dict(operation='solve',name=name,split='scaling',cache=str(OUT/'checkpoints'/name),seed=seed,shots=shots,batch=batch,threads=p),timeout=180)
        execute(dict(operation='prepare',name='h16_sto',split='scaling_boundary',geometry=chain(16,1.0),basis='sto-3g',cache=str(OUT/'checkpoints'/'h16_sto'),threads=2,memory_bytes=8*1024**3),timeout=60)
        module('concurrency')
        module('audit')
        module('accuracy_followup')
    module('evaluate'); module('evaluate','--large'); module('report')
    subprocess.run([sys.executable,'-m','unittest',PREFIX+'test_events',PREFIX+'test_validation'],check=True)

if __name__=='__main__': main()
