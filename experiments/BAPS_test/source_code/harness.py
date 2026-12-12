"""Data collection and small BAPS benchmark harness."""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import time
from pathlib import Path

import numpy as np

from experiments.demand_driven_sampling.source_code.prepare_workload_suite import OUT as DDS_OUT
from experiments.demand_driven_sampling.source_code.shared.config import DDSConfig
from experiments.demand_driven_sampling.source_code.shared.runner import DDSRunner
from experiments.demand_driven_sampling.source_code.shared.sampling import SampleProvider
from experiments.demand_driven_sampling.source_code.shared.state import SolveResult
from experiments.demand_driven_sampling.source_code.shared.subspace import Subspace
from experiments.demand_driven_sampling.source_code.shared.worker_adapter import WorkerAdapter
from experiments.demand_driven_sampling.source_code.shared.resources import calculate_resources
from experiments.demand_driven_sampling.source_code.shared.strategy_configs import DDS_FULL

from .core import BAPSPool, SignatureEnergyCache, conservative_gap, fit_fixed_exponents, median_target_dimension


ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parents[1] / "results"
CHECKPOINTS = DDS_OUT / "raw" / "preparation_suite" / "checkpoints"
MEMORY = 8 * 1024**3
HOST_RESERVE = 512 * 1024**2
SEEDS = (7, 11)
SHOT_GRID = (100, 250, 500, 1000, 2500, 5000, 10000, 25000,
             50000, 100000, 250000, 500000, 1000000)
WORKLOADS = ("h10_sto", "h12_sto", "h14_sto")
PROCESSORS = (1, 2, 4, 8)
QUANTUM_COSTS = (1e-6, 10e-6, 100e-6)
OVERHEAD = .02
THRESHOLD = .0016


def atomic_json(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False))
    tmp.replace(path)


def cache(name):
    return CHECKPOINTS / name


def runtime(name):
    data = np.load(cache(name) / "runtime.npz")
    n = int(data["norb"]); ne = tuple(map(int, data["nelec"]))
    return n, ne, math.comb(n, ne[0]) * math.comb(n, ne[1])


def workload_metadata():
    summary = json.loads((DDS_OUT / "reports" / "DDS_WORKLOAD_SUMMARY.json").read_text())
    return {row["name"]: row for row in summary if row["name"] in WORKLOADS}


def discovery_curves():
    rows = []
    for name in WORKLOADS:
        n, ne, theoretical = runtime(name)
        for seed in SEEDS:
            samples = np.load(cache(name) / f"samples_{seed}.npy", mmap_mode="r")
            configs, alpha, beta = set(), set(), set()
            counts_a, counts_b = {}, {}
            cursor = 0
            for target in SHOT_GRID:
                new_configs = new_a = new_b = 0
                for sample in samples[cursor:target]:
                    bits = tuple(bool(x) for x in sample)
                    if sum(bits[:n]) != ne[1] or sum(bits[n:]) != ne[0]:
                        continue
                    before = len(configs); configs.add(bits); new_configs += len(configs) - before
                    a = sum(int(x) << i for i, x in enumerate(bits[:n]))
                    b = sum(int(x) << i for i, x in enumerate(bits[n:]))
                    before = len(alpha); alpha.add(a); new_a += len(alpha) - before
                    before = len(beta); beta.add(b); new_b += len(beta) - before
                    counts_a[a] = counts_a.get(a, 0) + 1
                    counts_b[b] = counts_b.get(b, 0) + 1
                cursor = target
                valid = sum(counts_a.values())
                rows.append({
                    "workload": name, "seed": seed, "shots": target,
                    "unique_valid_configurations": len(configs),
                    "unique_alpha": len(alpha), "unique_beta": len(beta),
                    "duplicate_fraction": 1.0 - len(configs) / valid if valid else 0.0,
                    "new_configurations": new_configs, "new_alpha": new_a, "new_beta": new_b,
                    "alpha_singletons": sum(v == 1 for v in counts_a.values()),
                    "beta_singletons": sum(v == 1 for v in counts_b.values()),
                    "alpha_unseen_mass": sum(v == 1 for v in counts_a.values()) / valid if valid else 0.0,
                    "beta_unseen_mass": sum(v == 1 for v in counts_b.values()) / valid if valid else 0.0,
                    "configuration_coverage": len(configs) / theoretical,
                })
    atomic_json(OUT / "raw" / "discovery_curves.json", rows)
    return rows


def full_space_subspace(name):
    n, ne, _ = runtime(name)
    alpha = tuple(sorted(sum(1 << i for i in combo)
                         for combo in itertools.combinations(range(n), ne[1])))
    beta = tuple(sorted(sum(1 << i for i in combo)
                        for combo in itertools.combinations(range(n), ne[0])))
    return Subspace((), tuple(alpha), tuple(beta))


def solve_subspace(name, subspace, processors, tag, energy_cache, seed=7,
                   allow_cache=True):
    c = cache(name)
    settings = {"max_cycle": 100, "tol": 1e-9}
    hamiltonian = hashlib.sha256((c / "runtime.npz").read_bytes()).hexdigest()
    key = energy_cache.key(hamiltonian, subspace, settings)
    saved = energy_cache.get(key) if allow_cache else None
    if saved is not None and int(saved.get("processors", processors)) == processors:
        return dict(saved, cache_hit=True, logical_execution_seconds=saved["worker_wall_seconds"])
    adapter = WorkerAdapter(c, OUT / "raw" / "worker" / tag, seed, MEMORY,
                            run_tag=f"BAPS_test_{tag}_{name}_{seed}_{processors}")
    started = time.perf_counter()
    result = adapter.solve(subspace, processors)
    wall = time.perf_counter() - started
    row = {
        "workload": name, "seed": seed, "processors": processors,
        "determinant_dimension": subspace.dimension,
        "subspace_signature": subspace.signature_hash,
        "energy": None if not result.converged else result.energy,
        "converged": bool(result.converged), "solver_seconds": result.solver_seconds,
        "worker_wall_seconds": result.worker_wall_seconds or wall,
        "peak_memory_bytes": result.peak_memory_bytes, "status": result.status,
        "error": result.error, "cache_hit": False,
        "logical_execution_seconds": result.worker_wall_seconds or wall,
    }
    if result.status == "completed" and not energy_cache.get(key):
        energy_cache.put(key, row)
    return row


def full_space_solves(energy_cache):
    rows = []
    for name in ("h10_sto", "h12_sto"):
        sub = full_space_subspace(name)
        row = solve_subspace(name, sub, 1, "full_space", energy_cache)
        row.update({"comparison": "direct_full_space_fci", "sampling_bypassed": True})
        rows.append(row)
    atomic_json(OUT / "raw" / "full_space_solves.json", rows)
    return rows


def processor_profile(energy_cache):
    rows = []
    targets = {"h10_sto": 1000, "h12_sto": 1000, "h14_sto": 1000}
    for name, target in targets.items():
        n, ne, theoretical = runtime(name)
        stream = np.load(cache(name) / "samples_7.npy", mmap_mode="r")
        pool = BAPSPool(n, ne, theoretical); pool.ingest(stream[:100000])
        for processors in PROCESSORS:
            sub = pool.candidate(target, memory_feasible=lambda s: 16 * s.dimension * 8 + 512 * 1024**2 <= MEMORY)
            if sub is None:
                rows.append({"workload": name, "processors": processors, "status": "infeasible"})
                continue
            row = solve_subspace(name, sub, processors, "processor_profile", energy_cache,
                                 allow_cache=False)
            row["profile_target_dimension"] = target; rows.append(row)
    atomic_json(OUT / "raw" / "processor_profile.json", rows)
    return rows


def _memory_feasible(sub):
    return 16 * sub.dimension * 8 + 512 * 1024**2 <= MEMORY


def ladder_run(name, seed, policy, targets, energy_cache):
    n, ne, theoretical = runtime(name)
    samples = np.load(cache(name) / f"samples_{seed}.npy", mmap_mode="r")
    pool = BAPSPool(n, ne, theoretical)
    history, discoveries = [], []
    cursor = 0; previous = None; jumps = 0; skipped = 0
    target_index = 0
    while target_index < len(targets) and cursor < len(samples):
        target = int(targets[target_index])
        candidate = pool.candidate(target, previous, _memory_feasible)
        while candidate is None and cursor < len(samples):
            request = min(len(samples), cursor + (1000 if cursor < 10000 else 10000))
            discoveries.append(pool.ingest(samples[cursor:request]).__dict__)
            cursor = request
            candidate = pool.candidate(target, previous, _memory_feasible)
        if candidate is None:
            break
        row = solve_subspace(name, candidate, 1, policy, energy_cache, seed)
        row.update({"policy": policy, "requested_target_dimension": target,
                    "cumulative_shots": pool.shots, "unique_valid": len(pool.valid_counts),
                    "predictive_jumps": jumps, "skipped_rungs": skipped,
                    "status": row.get("status", "failed")})
        history.append(row)
        if row.get("converged"):
            previous = candidate
            fits = fit_fixed_exponents([(r["determinant_dimension"], r["energy"])
                                        for r in history if r.get("converged")])
            row["fits"] = [fit.__dict__ for fit in fits]
            row["conservative_gap"] = conservative_gap(row["energy"], fits)
            row["predicted_target_dimension"] = median_target_dimension(fits, THRESHOLD)
            if policy == "baps" and fits and row["predicted_target_dimension"]:
                predicted = min(max(row["determinant_dimension"] * 2,
                                    row["predicted_target_dimension"]),
                                row["determinant_dimension"] * 4)
                if predicted > target:
                    targets = list(targets[:target_index + 1]) + [int(predicted)] + list(targets[target_index + 1:])
                    jumps += 1; skipped += 1
            if (policy == "baps" and len(fits) >= 4 and
                    row.get("conservative_gap") is not None and
                    row["conservative_gap"] <= THRESHOLD and
                    pool.alpha_counts and pool.beta_counts and
                    (discoveries[-1]["alpha_unseen_mass"] if discoveries else 1) < .05 and
                    (discoveries[-1]["beta_unseen_mass"] if discoveries else 1) < .05):
                row["termination_reason"] = "estimated_convergence"; break
        target_index += 1
    if not history or "termination_reason" not in history[-1]:
        history[-1]["termination_reason"] = "completed_ladder" if history else "no_feasible_subspace"
    return {"workload": name, "seed": seed, "policy": policy,
            "history": history, "discoveries": discoveries,
            "termination_reason": history[-1]["termination_reason"]}


def run_ladders(energy_cache):
    rows = []
    target_map = {"h10_sto": [1000, 2000, 4000, 8000, 16000],
                  "h12_sto": [1000, 2000, 4000, 8000],
                  "h14_sto": [1000, 2000, 4000]}
    for name in WORKLOADS:
        for seed in SEEDS:
            rows.append(ladder_run(name, seed, "fixed", [target_map[name][-1]], energy_cache))
            rows.append(ladder_run(name, seed, "geometric", target_map[name], energy_cache))
            rows.append(ladder_run(name, seed, "baps", target_map[name], energy_cache))
    atomic_json(OUT / "raw" / "policy_runs.json", rows)
    return rows


def run_dds(energy_cache):
    rows = []
    for name in WORKLOADS:
        n, ne, theoretical = runtime(name)
        for seed in SEEDS:
            stream = np.load(cache(name) / f"samples_{seed}.npy", mmap_mode="r")
            valid = lambda sample, n=n, ne=ne: sum(sample[:n]) == ne[1] and sum(sample[n:]) == ne[0]
            config = DDSConfig(max_shots=100000, max_iterations=5)
            adapter = WorkerAdapter(cache(name), OUT / "raw" / "worker" / "dds", seed, MEMORY,
                                    run_tag=f"BAPS_test_dds_{name}_{seed}")
            runner = DDSRunner(SampleProvider(stream), adapter, theoretical, config,
                               available_processors=8, is_valid=valid)
            state = runner.run()
            rows.append({"workload": name, "seed": seed, "policy": "dds",
                         "history": state.history, "termination_reason": state.termination_reason,
                         "resources": calculate_resources(state, runner.pool.total_shots, 10e-6, OVERHEAD,
                                                           runner.selection_seconds, runner.controller_seconds,
                                                           runner.sample_ingestion_seconds, runner.other_execution_seconds)})
    atomic_json(OUT / "raw" / "dds_runs.json", rows)
    return rows

