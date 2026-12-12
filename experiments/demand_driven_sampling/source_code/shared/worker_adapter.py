"""Adapter from revealed pools to the validated SQD subprocess worker."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import numpy as np
import psutil
from qiskit_addon_sqd.fermion import batch_to_ci_strings

from .state import SolveResult
from .subspace import Subspace


class CPUProfileTable:
    def __init__(self, timings=None, profiles=None, neighbor_count=3):
        self.timings = timings or {}
        self.profiles = list(profiles or [])
        self.neighbor_count = int(neighbor_count)

    def predict(self, dimension, processors, active_orbitals=None,
                hamiltonian_fingerprint=None, subspace_signature=None):
        if self.profiles:
            candidates = self._nearest_profiles(
                dimension, active_orbitals, hamiltonian_fingerprint,
                subspace_signature
            )
            exact = [row for row in candidates
                     if row.get("_exact_match")]
            values = [float(row["median_solver_seconds"]) for row in (exact or candidates)
                if int(row["processors"]) == int(processors)
                and row.get("median_solver_seconds") is not None
            ]
            if not values:
                return None
            if exact:
                return values[0]
            weighted = []
            for row in candidates:
                if int(row["processors"]) == int(processors) and row.get("median_solver_seconds") is not None:
                    distance = max(float(row.get("_distance", 0.0)), 1e-12)
                    weighted.append((1.0 / distance, float(row["median_solver_seconds"])))
            total = sum(weight for weight, _ in weighted)
            return (sum(weight * value for weight, value in weighted) / total
                    if total else None)
        rows = [(int(d), float(v[processors])) for d, v in self.timings.items() if processors in v]
        if not rows:
            return None
        rows.sort()
        if dimension <= rows[0][0]:
            return rows[0][1]
        if dimension >= rows[-1][0]:
            return rows[-1][1]
        for (d0, t0), (d1, t1) in zip(rows, rows[1:]):
            if d0 <= dimension <= d1:
                return t0 + (t1 - t0) * (dimension - d0) / (d1 - d0)
        return rows[-1][1]

    def _nearest_profiles(self, dimension, active_orbitals,
                          hamiltonian_fingerprint, subspace_signature=None):
        if not self.profiles:
            return []
        # The neighbor set is selected from all profiled development spaces;
        # Hamiltonian identity remains an aggregation key and tie-breaker,
        # while dimension/orbital distance determines transferability.
        same = self.profiles
        groups = {}
        for row in same:
            key = (row.get("workload"), row.get("subspace_signature"),
                   int(row.get("determinant_dimension", 0)),
                   int(row.get("active_orbitals", 0)))
            groups.setdefault(key, []).append(row)
        d = max(float(dimension), 1.0)
        o = max(float(active_orbitals or 1), 1.0)
        ranked = sorted(
            groups.items(),
            key=lambda row: (
                abs(math.log(max(float(row[1][0]["determinant_dimension"]), 1.0) / d))
                + abs(math.log(max(float(row[1][0].get("active_orbitals", 1)), 1.0) / o)),
                row[1][0].get("workload", ""), row[1][0].get("subspace_signature", "")
            )
        )
        selected_keys = set()
        selected = []
        selected_groups = 0
        for key, values in ranked:
            group_key = (key[0], key[1])
            if group_key not in selected_keys:
                distance = (
                    abs(math.log(max(float(values[0]["determinant_dimension"]), 1.0) / d))
                    + abs(math.log(max(float(values[0].get("active_orbitals", 1)), 1.0) / o))
                )
                for value in values:
                    value = dict(value)
                    value["_distance"] = distance
                    value["_exact_match"] = (
                        subspace_signature is not None
                        and value.get("subspace_signature") == subspace_signature
                        and (hamiltonian_fingerprint is None
                             or value.get("hamiltonian_fingerprint") == hamiltonian_fingerprint)
                    )
                    selected.append(value)
                selected_keys.add(group_key)
                selected_groups += 1
            if selected_groups >= self.neighbor_count:
                break
        return selected


class WorkerAdapter:
    """Run the existing validated worker with only cumulative revealed shots."""
    POLL_INTERVAL_SECONDS = 0.02
    HOST_MEMORY_RESERVE_BYTES = 512 * 1024**2

    def __init__(self, cache, output_root, seed, memory_limit_bytes, run_tag=None,
                 timing_repetition_id=None):
        self.cache = Path(cache)
        self.output_root = Path(output_root)
        self.seed = int(seed)
        self.run_tag = run_tag
        self.timing_repetition_id = timing_repetition_id or "default"
        self.memory_limit_bytes = int(memory_limit_bytes)
        self.work_cache = self.output_root / "cache" / f"{self.cache.name}_{self.seed}"
        self.work_cache.mkdir(parents=True, exist_ok=True)
        source_runtime = self.cache / "runtime.npz"
        source_fingerprint = hashlib.sha256(source_runtime.read_bytes()).hexdigest()
        work_runtime = self.work_cache / "runtime.npz"
        if (not work_runtime.exists()
                or hashlib.sha256(work_runtime.read_bytes()).hexdigest() != source_fingerprint):
            shutil.copy2(source_runtime, work_runtime)
        self.data = np.load(work_runtime)
        self.hamiltonian_fingerprint = source_fingerprint
        self.worker_source = Path(__file__).resolve().parents[3] / "chemistry_marginal_progress" / "source_code" / "validated" / "worker.py"
        self.worker_source_hash = hashlib.sha256(self.worker_source.read_bytes()).hexdigest()
        self.n = int(self.data["norb"])
        self.ne = tuple(map(int, self.data["nelec"]))
        self.last_status = None
        self.last_preflight_reason = None

    def build_subspace(self, pool, requested_batch, previous_subspace=None):
        k = min(int(requested_batch), pool.unique_valid)
        if k <= 0:
            return None
        ranked = sorted(pool.valid_counts.items(), key=lambda pair: (-pair[1], pair[0]))
        selected = []
        seen = set()
        if previous_subspace is not None:
            for key in previous_subspace.selected_configurations:
                if key not in pool.valid_counts:
                    raise RuntimeError("Missing previous sample")
                if key not in seen:
                    selected.append(key)
                    seen.add(key)
        if len(selected) > k:
            return None
        for key, count in ranked:
            if len(selected) >= k:
                break
            if key not in seen:
                selected.append(key)
                seen.add(key)
        if not selected:
            return None
        bits = np.asarray(selected, dtype=bool)
        alpha, beta = batch_to_ci_strings(bits, self.n)
        return Subspace(tuple(selected), tuple(sorted(set(map(int, alpha)))), tuple(sorted(set(map(int, beta)))))

    def memory_feasible(self, subspace):
        estimate = 16 * subspace.dimension * 8 + 512 * 1024**2
        if estimate > self.memory_limit_bytes:
            self.last_preflight_reason = (
                f"estimated working set {estimate} exceeds limit {self.memory_limit_bytes}"
            )
            return False
        available = psutil.virtual_memory().available
        if available < self.HOST_MEMORY_RESERVE_BYTES:
            self.last_preflight_reason = (
                f"host available memory {available} below reserve "
                f"{self.HOST_MEMORY_RESERVE_BYTES}"
            )
            return False
        self.last_preflight_reason = None
        return True

    def solve(self, subspace, processors, pool=None, fresh_retry=False):
        task = {
            "operation": "solve_explicit_subspace", "protocol_version": "explicit_subspace_v1",
            "name": self.cache.name, "cache": str(self.work_cache),
            "alpha_strings": list(subspace.alpha_strings), "beta_strings": list(subspace.beta_strings),
            "expected_dimension": int(subspace.dimension), "expected_signature": subspace.signature_hash,
            "threads": int(processors), "memory_limit_bytes": self.memory_limit_bytes,
            "solver_settings": {"max_cycle": 100, "tol": 1e-9},
            "run_identifier": str(self.run_tag or "default"),
            "timing_repetition_identifier": str(self.timing_repetition_id),
        }
        if self.run_tag is not None:
            task["profile_tag"] = str(self.run_tag)
        if fresh_retry:
            task["fresh_retry_identifier"] = str(time.time_ns())
        status = self._execute(task, fresh_retry=fresh_retry)
        self.last_status = status
        if status["status"] != "completed":
            return SolveResult(float("nan"), False, None, processors,
                               int(status.get("aggregate_peak_rss_bytes", 0)),
                               worker_wall_seconds=float(status.get("wall_seconds", 0.0)),
                               status=str(status["status"]), error=status.get("error") or status.get("memory_termination_reason"))
        m = status["measurement"]
        assert m["determinant_dimension"] == subspace.dimension
        assert m["subspace_signature"] == subspace.signature_hash
        assert m["actual_pyscf_threads"] == processors
        return SolveResult(float(m["energy"]), bool(m.get("convergence", False)),
                           float(m["classical_seconds"]), int(processors),
                           int(status.get("aggregate_peak_rss_bytes", 0)), m.get("occupations"),
                           worker_wall_seconds=float(status.get("wall_seconds", 0.0)),
                           status="completed")

    def _execute(self, task, fresh_retry=False):
        identity = self._cache_identity(task)
        key = hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]
        directory = self.output_root / "raw" / key
        directory.mkdir(parents=True, exist_ok=True)
        status_path = directory / "status.json"
        if status_path.exists():
            saved = json.loads(status_path.read_text())
            if saved.get("status") == "completed" and saved.get("task", {}).get("cache_identity") == identity:
                measurement = saved.get("measurement")
                if measurement is None and (directory / "measurement.json").exists():
                    measurement = json.loads((directory / "measurement.json").read_text())
                if self._measurement_matches(measurement, task):
                    saved["measurement"] = measurement
                    return saved
                # Do not reuse an artifact whose identity is inconsistent.
                directory = self.output_root / "raw" / f"{key}-invalidated-{time.time_ns()}"
                directory.mkdir(parents=True, exist_ok=True)
            elif not fresh_retry:
                # A failed attempt is an attempt, even when a stale measurement
                # file happens to be present beside it.
                return saved
            else:
                directory = self.output_root / "raw" / f"{key}-retry-{time.time_ns()}"
                directory.mkdir(parents=True, exist_ok=True)
        task = dict(task, output=str(directory / "measurement.json"), cache_identity=identity)
        (directory / "task.json").write_text(json.dumps(task, indent=2))
        env = dict(os.environ)
        for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
            env[name] = str(task["threads"])
        start = time.perf_counter()
        log_handle = (directory / "worker.log").open("w")
        proc = None
        try:
            proc = subprocess.Popen([sys.executable, str(self.worker_source), str(directory / "task.json")], env=env,
                                    stdout=log_handle, stderr=subprocess.STDOUT)
        except Exception as exc:
            log_handle.close()
            result = {"status": "failed", "error": repr(exc),
                      "wall_seconds": time.perf_counter() - start,
                      "aggregate_peak_rss_bytes": 0, "output": str(directory),
                      "task": task}
            status_path.write_text(json.dumps(result, indent=2))
            return result
        peak = 0
        memory_limited = False
        memory_termination_reason = None
        # The monitor includes this controller process and the worker tree.
        try:
            root = psutil.Process(proc.pid)
            while proc.poll() is None:
                try:
                    members = [psutil.Process(os.getpid()), root] + root.children(recursive=True)
                    unique = {p.pid: p for p in members}
                    peak = max(peak, sum(p.memory_info().rss for p in unique.values() if p.is_running()))
                except psutil.NoSuchProcess:
                    # The process may have exited between poll() and the RSS
                    # query. Always wait below before classifying the result.
                    break
                if peak > self.memory_limit_bytes:
                    memory_limited = True
                    memory_termination_reason = "process_tree_rss_exceeded_experiment_limit"
                elif psutil.virtual_memory().available < self.HOST_MEMORY_RESERVE_BYTES:
                    memory_limited = True
                    memory_termination_reason = "host_available_memory_below_reserve"
                if memory_limited:
                    for child in root.children(recursive=True):
                        try:
                            child.kill()
                        except psutil.NoSuchProcess:
                            pass
                    try:
                        root.kill()
                    except psutil.NoSuchProcess:
                        pass
                    break
                time.sleep(self.POLL_INTERVAL_SECONDS)
            proc.wait()
            result = {"status": "memory_limit" if memory_limited else ("completed" if proc.returncode == 0 else "failed"),
                      "exit_code": proc.returncode,
                      "memory_termination_reason": memory_termination_reason,
                      "memory_poll_interval_seconds": self.POLL_INTERVAL_SECONDS,
                      "host_memory_reserve_bytes": self.HOST_MEMORY_RESERVE_BYTES}
        except Exception as exc:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            result = {"status": "failed", "error": repr(exc)}
        finally:
            log_handle.close()
        result.update(task=task, wall_seconds=time.perf_counter() - start,
                      aggregate_peak_rss_bytes=peak, output=str(directory))
        if result["status"] == "completed":
            result["measurement"] = json.loads(Path(task["output"]).read_text())
        status_path.write_text(json.dumps(result, indent=2))
        return result

    def _cache_identity(self, task):
        return {
            "hamiltonian_fingerprint": self.hamiltonian_fingerprint,
            "subspace_signature": task.get("expected_signature"),
            "processors": int(task["threads"]),
            "solver_settings": task.get("solver_settings", {}),
            "worker_source_hash": self.worker_source_hash,
            "run_identifier": task.get("run_identifier", str(self.run_tag or "default")),
            "timing_repetition_identifier": task.get("timing_repetition_identifier", str(self.timing_repetition_id)),
            "protocol_version": task.get("protocol_version"),
            "fresh_retry_identifier": task.get("fresh_retry_identifier"),
        }

    @staticmethod
    def _measurement_matches(measurement, task):
        if not isinstance(measurement, dict):
            return False
        # The original sample-selecting protocol has no explicit-space
        # identity fields; preserve its backward-compatible resume behavior.
        if "expected_dimension" not in task:
            return True
        return (
            measurement.get("determinant_dimension") == int(task["expected_dimension"])
            and measurement.get("subspace_signature") == task["expected_signature"]
            and measurement.get("actual_pyscf_threads") == int(task["threads"])
        )
