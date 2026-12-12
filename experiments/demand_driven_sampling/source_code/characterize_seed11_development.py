"""Missing seed-11 exact-FCI development characterization for policy tuning."""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

import numpy as np

from .prepare_workload_suite import CHECKPOINTS, OUT
from .shared.sampling import SamplePool
from .shared.worker_adapter import WorkerAdapter


EXACT_DEVELOPMENT = (
    "h2_sto", "lih_sto", "lih_stretched_sto", "beh2_sto", "h2o_sto",
    "co_sto", "co_stretched_sto", "h8_sto", "h10_sto",
)
SHOTS = (1000, 10000, 100000, 1000000)
BATCHES = (100, 500, 2000, 10000)
MEMORY_LIMIT = 8 * 1024**3
ROOT = OUT / "raw" / "characterization_seed11_development"


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    output = ROOT / "records.json"
    rows = json.loads(output.read_text()) if output.exists() else []
    done = {(r["workload"], r["seed"], r["requested_shots"], r["requested_batch"])
            for r in rows}
    for name in EXACT_DEVELOPMENT:
        cache = CHECKPOINTS / name
        runtime = np.load(cache / "runtime.npz")
        n = int(runtime["norb"])
        ne = tuple(map(int, runtime["nelec"]))
        reference = json.loads((cache / "evaluation.json").read_text())
        stream = np.load(cache / "samples_11.npy", mmap_mode="r")
        is_valid = lambda sample, n=n, ne=ne: sum(sample[:n]) == ne[1] and sum(sample[n:]) == ne[0]
        pool = SamplePool(is_valid)
        adapter = WorkerAdapter(cache, ROOT / name, 11, MEMORY_LIMIT,
                                run_tag="policy_tuning_seed11")
        solved = {}
        previous = 0
        for shots in SHOTS:
            pool.ingest(stream[previous:shots], shots - previous)
            previous = shots
            for batch in BATCHES:
                key = (name, 11, shots, batch)
                if key in done:
                    continue
                started = time.perf_counter()
                candidate = adapter.build_subspace(pool, batch)
                row = {
                    "workload": name, "seed": 11,
                    "requested_shots": shots, "requested_batch": batch,
                    "available_unique_valid": pool.unique_valid,
                    "reference_method": reference.get("method"),
                    "reference_exact": reference.get("exact_within_basis"),
                    "status": None,
                }
                if candidate is None:
                    row.update(status="no_feasible_subspace", reason="empty_or_clipped_pool")
                elif candidate.signature_hash in solved:
                    original = solved[candidate.signature_hash]
                    row.update({
                        "status": "duplicate_determinant_space",
                        "reason": "signature_already_solved",
                        "selected_configurations": candidate.selected_count,
                        "determinant_dimension": candidate.dimension,
                        "subspace_signature": candidate.signature_hash,
                        "energy": original.get("energy"),
                        "converged": original.get("converged"),
                        "reference_error_ha": original.get("reference_error_ha"),
                        "solver_seconds": original.get("solver_seconds"),
                        "worker_wall_seconds": original.get("worker_wall_seconds"),
                        "peak_memory_bytes": original.get("peak_memory_bytes"),
                        "reused_measurement": True,
                        "reused_from_attempt": original.get("attempt_key"),
                    })
                elif not adapter.memory_feasible(candidate):
                    row.update(status="memory_preflight_rejected",
                               reason=adapter.last_preflight_reason,
                               selected_configurations=candidate.selected_count,
                               determinant_dimension=candidate.dimension,
                               subspace_signature=candidate.signature_hash)
                else:
                    adapter.timing_repetition_id = f"seed11_shots_{shots}_batch_{batch}"
                    result = adapter.solve(candidate, 1, pool)
                    status = adapter.last_status or {}
                    row.update({
                        "attempt_key": f"{name}:11:{shots}:{batch}",
                        "status": status.get("status", result.status),
                        "selected_configurations": candidate.selected_count,
                        "determinant_dimension": candidate.dimension,
                        "subspace_signature": candidate.signature_hash,
                        "energy": (float(result.energy) if result.converged and math.isfinite(result.energy) else None),
                        "converged": bool(result.converged),
                        "solver_seconds": result.solver_seconds,
                        "worker_wall_seconds": result.worker_wall_seconds,
                        "peak_memory_bytes": result.peak_memory_bytes,
                        "raw_output": status.get("output"),
                    })
                    if row["energy"] is not None and row["reference_exact"]:
                        row["reference_error_ha"] = abs(row["energy"] - float(reference["energy"]))
                    solved[candidate.signature_hash] = row
                row["attempt_key"] = row.get("attempt_key", f"{name}:11:{shots}:{batch}")
                row["selection_seconds"] = time.perf_counter() - started
                row["timing_status"] = "measured_selection_only"
                row["valid_samples"] = pool.valid_samples
                rows.append(row)
                output.write_text(json.dumps(rows, indent=2, allow_nan=False))
                print(json.dumps({"workload": name, "seed": 11,
                                  "shots": shots, "batch": batch,
                                  "status": row["status"],
                                  "dimension": row.get("determinant_dimension")}), flush=True)
    print(json.dumps({"records": len(rows), "output": str(output)}))


if __name__ == "__main__":
    main()
