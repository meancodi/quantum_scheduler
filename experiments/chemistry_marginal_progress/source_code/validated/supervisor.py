"""Resumable subprocess experiments with aggregate RSS and timeout guards."""
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
import psutil

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'results'/'validated_v2'
WORKER = Path(__file__).with_name('worker.py')


def execute(task, timeout=300, resume=True):
    key = hashlib.sha256(json.dumps(task, sort_keys=True).encode()).hexdigest()[:16]
    directory = OUT/'raw'/key; directory.mkdir(parents=True, exist_ok=True)
    status_path = directory/'status.json'
    if resume and status_path.exists(): return json.loads(status_path.read_text())
    task = dict(task, output=str(directory/'measurement.json'))
    (directory/'task.json').write_text(json.dumps(task, indent=2))
    env = dict(os.environ)
    for name in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:
        env[name] = str(task['threads'])
    start=time.perf_counter(); peak=0; series=[]; status='completed'
    baseline=psutil.Process().memory_info().rss
    memory_limit=int(task.get('memory_limit_bytes',os.environ.get('SQD_MEMORY_LIMIT_BYTES',8*1024**3)))
    with (directory/'worker.log').open('w') as log:
        proc=subprocess.Popen([sys.executable,str(WORKER),str(directory/'task.json')],env=env,stdout=log,stderr=log)
        while proc.poll() is None:
            try:
                parent=psutil.Process(os.getpid()); members=[parent]+parent.children(recursive=True)
                rss=sum(p.memory_info().rss for p in members if p.is_running())
                peak=max(peak,rss); series.append([time.perf_counter()-start,rss])
                if rss>memory_limit or psutil.virtual_memory().available<512*1024**2:
                    status='memory_limit'
                elif time.perf_counter()-start>timeout: status='timeout'
                if status!='completed':
                    child=psutil.Process(proc.pid)
                    for p in child.children(recursive=True): p.kill()
                    child.kill(); break
            except psutil.NoSuchProcess: pass
            time.sleep(.02)
        proc.wait()
    if status=='completed' and proc.returncode: status='failed'
    result=dict(key=key,task=task,status=status,wall_seconds=time.perf_counter()-start,
                aggregate_peak_rss_bytes=peak,incremental_peak_rss_bytes=max(0,peak-baseline),memory_limit_bytes=memory_limit,
                worker_source_sha256=hashlib.sha256(WORKER.read_bytes()).hexdigest(),output=str(directory),exit_code=proc.returncode)
    if status=='completed': result['measurement']=json.loads(Path(task['output']).read_text())
    (directory/'memory.json').write_text(json.dumps(series))
    status_path.write_text(json.dumps(result,indent=2))
    with (OUT/'manifest.jsonl').open('a') as f: f.write(json.dumps(result)+'\n')
    print(task.get('name'),task['operation'],status,round(result['wall_seconds'],2),flush=True)
    return result
