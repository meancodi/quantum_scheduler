from __future__ import annotations

import json
from pathlib import Path
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
SHARED = ROOT / "experiments" / "sqd_demo" / "source_code"
if str(SHARED) not in sys.path: sys.path.insert(0, str(SHARED))

from shared.molecular_setup import prepare_molecule
from shared.molecules import workloads
from shared.measure import measure_call, thread_limit
from shared.quantum_sampler import prepare_circuit, sample
from shared.sqd import SQDExecution
from source_code.scheduler import Job
from source_code.strategies import (CPUAdaptiveScheduler, FIFOScheduler, IBMWorkflowScheduler,
                                    PolluxInspiredScheduler, QonductorScheduler,
                                    StageBalancedScheduler, MarginalProgressScheduler)

EXPERIMENT = Path(__file__).resolve().parents[1]

_FULL_DATA = {spec.name: prepare_molecule(spec) for spec in workloads()}
REFERENCE_CACHE = {name: data.reference_energy for name, data in _FULL_DATA.items()}
# The scheduler receives this runtime-only view. It has no reference-energy field.
DATA_CACHE = {name: SimpleNamespace(spec=data.spec, h1=data.h1, h2=data.h2,
                                    nuclear_repulsion=data.nuclear_repulsion,
                                    n_orbitals=data.n_orbitals, n_alpha=data.n_alpha,
                                    n_beta=data.n_beta)
              for name, data in _FULL_DATA.items()}

def run_scheduler(scheduler_class, repetition, specs):
    jobs = [Job(f"{spec.name}-r{repetition}", DATA_CACHE[spec.name], spec.seed + repetition, max_rounds=6) for spec in specs]
    scheduler = scheduler_class(total_processors=4, quantum_seconds_per_shot=0.0005)
    try:
        result = scheduler.run(jobs)
        status, error = "completed", None
    except Exception as exc:
        result = {"scheduler": scheduler.name, "makespan_seconds": None, "timeline": [], "jobs": []}
        status, error = "failed", repr(exc)
    result["repetition"] = repetition
    result["status"] = status
    result["error"] = error
    result["workloads"] = [{"name": spec.name, "geometry": spec.geometry, "basis": spec.basis,
                             "active_electrons": [DATA_CACHE[spec.name].n_alpha, DATA_CACHE[spec.name].n_beta],
                             "active_orbitals": DATA_CACHE[spec.name].n_orbitals,
                             "qubits": 2 * DATA_CACHE[spec.name].n_orbitals} for spec in specs]
    result["evaluation_only"] = [{"job_id": job.job_id, "reference_energy": REFERENCE_CACHE[job.data.spec.name],
                                   "absolute_error": abs(job.history[-1]["energy"] - REFERENCE_CACHE[job.data.spec.name]) if job.history else None} for job in jobs]
    return result

def main():
    records = []
    strategies = [FIFOScheduler, StageBalancedScheduler, CPUAdaptiveScheduler,
                  QonductorScheduler, IBMWorkflowScheduler, PolluxInspiredScheduler,
                  MarginalProgressScheduler]
    specs = workloads()
    for repetition in range(2):
        for strategy in strategies:
            records.append(run_scheduler(strategy, repetition, specs))
    raw = EXPERIMENT / "results" / "raw"; raw.mkdir(parents=True, exist_ok=True)
    (raw / "comparison.json").write_text(json.dumps(records, indent=2) + "\n")
    def real_classical_job(spec):
        data = DATA_CACHE[spec.name]
        circuit = prepare_circuit(2 * data.n_orbitals, spec.seed)
        samples, simulator_seconds = sample(circuit, 500, spec.seed)
        execution = SQDExecution(data); execution.add_samples(samples)
        with thread_limit(2): result, measurement = measure_call(lambda: execution.run(100, spec.seed))
        return {"molecule": spec.name, "simulator_seconds": simulator_seconds, "classical_seconds": result.seconds, **measurement}
    isolated_start = time.perf_counter(); isolated = [real_classical_job(spec) for spec in workloads()[:2]]
    isolated_wall = time.perf_counter() - isolated_start
    concurrent_start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=2) as pool: concurrent = list(pool.map(real_classical_job, workloads()[:2]))
    concurrent_wall = time.perf_counter() - concurrent_start
    (raw / "real_concurrency_validation.json").write_text(json.dumps({"isolated": isolated, "concurrent": concurrent,
        "isolated_wall_seconds": isolated_wall, "concurrent_wall_seconds": concurrent_wall}, indent=2) + "\n")
    print(json.dumps(records, indent=2))

if __name__ == "__main__": main()
