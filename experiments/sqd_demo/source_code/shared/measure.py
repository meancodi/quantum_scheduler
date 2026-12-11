import os
import time
from contextlib import contextmanager
import psutil

@contextmanager
def thread_limit(threads):
    names = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS")
    old = {n: os.environ.get(n) for n in names}
    for n in names: os.environ[n] = str(threads)
    try: yield
    finally:
        for n, v in old.items():
            if v is None: os.environ.pop(n, None)
            else: os.environ[n] = v

def measure_call(fn):
    process = psutil.Process(os.getpid()); before = process.cpu_times(); rss0 = process.memory_info().rss
    start = time.perf_counter(); value = fn(); elapsed = time.perf_counter() - start
    after = process.cpu_times(); rss1 = process.memory_info().rss
    cpu = (after.user + after.system) - (before.user + before.system)
    return value, {"wall_seconds": elapsed, "cpu_seconds": cpu, "peak_rss_bytes": max(rss0, rss1),
                   "cpu_utilization_percent": 100 * cpu / elapsed if elapsed else 0}
