"""Three-repeat CPU profile on actual H12 subspaces and the validated worker."""
from __future__ import annotations

import json
import statistics
from pathlib import Path

import numpy as np

from .run_integration import OUT, cache_for
from .shared.sampling import SamplePool
from .shared.worker_adapter import WorkerAdapter


def main():
    cache = cache_for("h12_sto")
    stream = np.load(cache / "samples_7.npy", mmap_mode="r")
    runtime = np.load(cache / "runtime.npz")
    n = int(runtime["norb"]); na, nb = map(int, runtime["nelec"])
    is_valid = lambda sample: sum(sample[:n]) == nb and sum(sample[n:]) == na
    pool = SamplePool(is_valid); pool.ingest(stream[:100000], 100000)
    raw = []
    for batch in (100, 300, 600):
        adapter = WorkerAdapter(cache, OUT / "raw" / "cpu_profile", 7, 8 * 1024**3,
                                run_tag=f"dim_{batch}")
        subspace = adapter.build_subspace(pool, batch)
        if subspace is None or not adapter.memory_feasible(subspace):
            raw.append({"batch": batch, "status": "skipped", "dimension": subspace.dimension if subspace else None})
            continue
        for processors in (1, 2, 4, 8, 16):
            for repetition in range(3):
                adapter.run_tag = f"dim_{batch}_cpu_{processors}"
                adapter.timing_repetition_id = f"rep_{repetition}"
                result = adapter.solve(subspace, processors, pool)
                raw.append({"batch": batch, "dimension": subspace.dimension, "processors": processors,
                            "repetition": repetition, "solver_seconds": result.solver_seconds,
                            "peak_memory_bytes": result.peak_memory_bytes, "converged": result.converged,
                            "status": adapter.last_status.get("status") if adapter.last_status else "unknown"})
                print(json.dumps(raw[-1]), flush=True)
    medians = []
    for batch in (100, 300, 600):
        for processors in (1, 2, 4, 8, 16):
            rows = [row for row in raw if row.get("batch") == batch and row.get("processors") == processors and row.get("converged")]
            if rows:
                medians.append({"batch": batch, "dimension": rows[0]["dimension"], "processors": processors,
                                "median_solver_seconds": statistics.median(row["solver_seconds"] for row in rows),
                                "median_peak_memory_bytes": statistics.median(row["peak_memory_bytes"] for row in rows),
                                "repetitions": len(rows)})
    path = OUT / "raw" / "cpu_profile_real.json"; path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"workload": "h12_sto", "seed": 7, "raw": raw, "medians": medians}, indent=2))
    print(json.dumps({"raw_rows": len(raw), "median_rows": len(medians), "output": str(path)}))


if __name__ == "__main__": main()
