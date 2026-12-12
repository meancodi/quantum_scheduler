"""Execute the bounded BAPS feasibility experiment."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from .harness import OUT, SEEDS, WORKLOADS, discovery_curves, full_space_solves, processor_profile, run_dds, run_ladders
from .core import SignatureEnergyCache


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-full-space", action="store_true")
    parser.add_argument("--skip-dds", action="store_true")
    args = parser.parse_args()
    started = time.perf_counter()
    OUT.mkdir(parents=True, exist_ok=True)
    cache = SignatureEnergyCache(OUT / "raw" / "energy_cache.json")
    manifest = {
        "workloads": list(WORKLOADS), "seeds": list(SEEDS),
        "processors": [1, 2, 4, 8], "quantum_costs": [1e-6, 10e-6, 100e-6],
        "memory_limit_bytes": 8 * 1024**3, "host_memory_reserve_bytes": 512 * 1024**2,
        "reference_policy": "post_execution_only",
    }
    (OUT / "raw" / "benchmark_manifest.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps({"stage": "discovery", "workloads": list(WORKLOADS)}), flush=True)
    discovery_curves()
    print(json.dumps({"stage": "processor_profile"}), flush=True)
    processor_profile(cache)
    if not args.skip_full_space:
        print(json.dumps({"stage": "full_space_h10_h12"}), flush=True)
        full_space_solves(cache)
    print(json.dumps({"stage": "nested_geometric_and_baps"}), flush=True)
    run_ladders(cache)
    if not args.skip_dds:
        print(json.dumps({"stage": "dds_comparison"}), flush=True)
        run_dds(cache)
    print(json.dumps({"stage": "complete", "elapsed_seconds": time.perf_counter() - started}), flush=True)


if __name__ == "__main__":
    main()
