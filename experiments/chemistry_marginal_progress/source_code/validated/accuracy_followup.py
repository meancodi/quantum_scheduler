"""Predeclared accuracy-first extension; excluded from policy/model tuning."""
from .supervisor import execute,OUT
from .campaign import chain

def main():
    for n in [12,14]:
        name=f'h{n}_1m'; cache=OUT/'checkpoints'/name
        preparation=execute(dict(operation='prepare',name=name,split='accuracy_followup',geometry=chain(n,1.),basis='sto-3g',
            cache=str(cache),threads=4,memory_bytes=8*1024**3,shots=1000000),timeout=600)
        if preparation['status']!='completed': continue
        for seed in [7,11,19,23,31]:
            execute(dict(operation='solve',name=name,split='accuracy_followup',cache=str(cache),seed=seed,shots=1000000,batch=50000,threads=4),timeout=180)

if __name__=='__main__': main()
