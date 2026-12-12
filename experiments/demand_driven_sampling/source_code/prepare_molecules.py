"""Prepare the requested initial molecular integration workloads in this experiment."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import psutil


ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parents[1] / "results"
WORKER = ROOT / "experiments" / "chemistry_marginal_progress" / "source_code" / "validated" / "worker.py"
MEMORY = 8 * 1024**3

WORKLOADS = {
    "lih_sto": ("Li 0 0 0; H 0 0 1.595", "sto-3g"),
    "beh2_sto": ("Be 0 0 0; H 0 1.326 0; H 0 -1.326 0", "sto-3g"),
    "h2o_sto": ("O 0 0 0; H 0.758 0.584 0; H -0.758 0.584 0", "sto-3g"),
    "nh3_sto": ("N 0 0 0.116; H 0 0.939 -0.272; H 0.813 -0.470 -0.272; H -0.813 -0.470 -0.272", "sto-3g"),
    "n2_sto": ("N 0 0 -0.5488; N 0 0 0.5488", "sto-3g"),
}


def prepare(name, geometry, basis):
    cache = OUT / "raw" / "preparation" / "cache" / name
    cache.mkdir(parents=True, exist_ok=True)
    task = {"operation": "prepare", "name": name, "geometry": geometry, "basis": basis,
            "cache": str(cache), "threads": 2, "shots": 100000, "seeds": [7],
            "memory_bytes": MEMORY, "memory_limit_bytes": MEMORY}
    key = hashlib.sha256(json.dumps(task, sort_keys=True).encode()).hexdigest()[:16]
    directory = OUT / "raw" / "preparation" / key
    directory.mkdir(parents=True, exist_ok=True)
    status_path = directory / "status.json"
    if status_path.exists():
        return json.loads(status_path.read_text())
    task["output"] = str(directory / "measurement.json")
    (directory / "task.json").write_text(json.dumps(task, indent=2))
    env = dict(os.environ)
    for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        env[variable] = "2"
    start = time.perf_counter()
    log = (directory / "worker.log").open("w")
    proc = subprocess.Popen([sys.executable, str(WORKER), str(directory / "task.json")], env=env,
                            stdout=log, stderr=subprocess.STDOUT)
    peak = 0
    status = "completed"
    try:
        root = psutil.Process(proc.pid)
        while proc.poll() is None:
            try:
                members = [root] + root.children(recursive=True)
                peak = max(peak, sum(p.memory_info().rss for p in members if p.is_running()))
            except psutil.NoSuchProcess:
                break
            if peak > MEMORY:
                status = "memory_limit"
                for child in root.children(recursive=True):
                    try: child.kill()
                    except psutil.NoSuchProcess: pass
                try: root.kill()
                except psutil.NoSuchProcess: pass
                break
            time.sleep(.05)
    finally:
        proc.wait(); log.close()
    if proc.returncode and status == "completed":
        status = "failed"
    result = {"status": status, "task": task, "wall_seconds": time.perf_counter() - start,
              "aggregate_peak_rss_bytes": peak, "output": str(directory), "exit_code": proc.returncode}
    if status == "completed" and Path(task["output"]).exists():
        result["measurement"] = json.loads(Path(task["output"]).read_text())
    status_path.write_text(json.dumps(result, indent=2))
    return result


def main():
    names = sys.argv[1:] or list(WORKLOADS)
    summary = []
    for name in names:
        if name not in WORKLOADS:
            raise SystemExit(f"unknown workload: {name}")
        row = prepare(name, *WORKLOADS[name])
        summary.append({"name": name, "status": row["status"], "wall_seconds": row["wall_seconds"],
                        "peak_memory_bytes": row.get("aggregate_peak_rss_bytes"),
                        "error": row.get("error")})
        print(json.dumps(summary[-1]), flush=True)
    report = OUT / "reports" / "preparation_summary.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(summary, indent=2))


if __name__ == "__main__": main()
