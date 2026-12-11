"""Real subprocess concurrency, never overlapping in-process thread controls."""
import json
import time
from concurrent.futures import ThreadPoolExecutor
from .supervisor import execute, OUT

def main():
    if (OUT/'concurrency.json').exists():
        saved=json.loads((OUT/'concurrency.json').read_text())
        if len(saved)==4 and all(r['status']=='completed' for g in saved for r in g['results']):
            print('Resuming completed concurrency groups; original wall timings preserved')
            return
    groups=[]
    for count,threads in [(2,2),(3,2),(4,2),(4,8)]:
        tasks=[dict(operation='solve',name='h14_sto' if i%2==0 else 'h12_sto',split='concurrency',
                    cache=str(OUT/'checkpoints'/('h14_sto' if i%2==0 else 'h12_sto')),seed=7,shots=100000,batch=10000,
                    threads=threads,concurrency_group=f'{count}x{threads}',replica=i) for i in range(count)]
        start=time.perf_counter()
        with ThreadPoolExecutor(max_workers=count) as pool:
            results=list(pool.map(execute,tasks))
        groups.append(dict(count=count,threads=threads,allocated_threads=count*threads,wall_seconds=time.perf_counter()-start,
                           peak_aggregate_rss_bytes=max(r['aggregate_peak_rss_bytes'] for r in results),results=results))
        (OUT/'concurrency.json').write_text(json.dumps(groups,indent=2))
    print('Concurrent groups:',len(groups))

if __name__=='__main__': main()
