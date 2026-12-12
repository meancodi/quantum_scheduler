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
from qiskit_addon_sqd.fermion import batch_to_ci_strings

from .state import SolveResult
from .subspace import Subspace


class CPUProfileTable:
    def __init__(self, timings=None):
        self.timings = timings or {}

    def predict(self, dimension, processors):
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


class WorkerAdapter:
    """Run the existing validated worker with only cumulative revealed shots."""
    def __init__(self, cache, output_root, seed, memory_limit_bytes, run_tag=None):
        self.cache = Path(cache)
        self.output_root = Path(output_root)
        self.seed = int(seed)
        self.run_tag = run_tag
        self.memory_limit_bytes = int(memory_limit_bytes)
        self.work_cache = self.output_root / "cache" / f"{self.cache.name}_{self.seed}"
        self.work_cache.mkdir(parents=True, exist_ok=True)
        if not (self.work_cache / "runtime.npz").exists():
            shutil.copy2(self.cache / "runtime.npz", self.work_cache / "runtime.npz")
        self.data = np.load(self.work_cache / "runtime.npz")
        self.n = int(self.data["norb"])
        self.ne = tuple(map(int, self.data["nelec"]))
        self.last_status = None

    def build_subspace(self, pool, requested_batch, previous_subspace=None):
        rows = sorted(pool.valid_counts.items(), key=lambda pair: (-pair[1], list(pool.valid_counts).index(pair[0])))
        selected = tuple(key for key, _ in rows[:int(requested_batch)])
        if not selected:
            return None
        bits = np.asarray(selected, dtype=bool)
        alpha, beta = batch_to_ci_strings(bits, self.n)
        alpha = tuple(sorted(set(map(int, alpha))))
        beta = tuple(sorted(set(map(int, beta))))
        return Subspace(selected, alpha, beta)

    def memory_feasible(self, subspace):
        estimate = 16 * subspace.dimension * 8 + 512 * 1024**2
        return estimate <= self.memory_limit_bytes and psutil_available(self.memory_limit_bytes)

    def solve(self, subspace, processors, pool):
        # The validated worker consumes the exact cumulative prefix.  Writing
        # this cache is an execution-side action; the controller receives no
        # access to the unrevealed provider stream.
        prefix = np.asarray(list(pool.valid_counts.elements()) if False else list(pool.counts.elements()), dtype=bool)
        sample_path = self.work_cache / f"samples_{self.seed}.npy"
        np.save(sample_path, prefix)
        task = {
            "operation": "solve", "name": self.cache.name, "cache": str(self.work_cache),
            "seed": self.seed, "shots": int(pool.total_shots), "batch": int(subspace.selected_count),
            "threads": int(processors), "memory_limit_bytes": self.memory_limit_bytes,
        }
        if self.run_tag is not None:
            task["profile_tag"] = str(self.run_tag)
        status = self._execute(task)
        self.last_status = status
        if status["status"] != "completed":
            return SolveResult(float("nan"), False, float(status.get("wall_seconds", 0.0)), processors,
                               int(status.get("aggregate_peak_rss_bytes", 0)))
        m = status["measurement"]
        return SolveResult(float(m["energy"]), bool(m.get("convergence", False)),
                           float(m["classical_seconds"]), int(processors),
                           int(status.get("aggregate_peak_rss_bytes", 0)), m.get("occupations"))

    def _execute(self, task):
        key = hashlib.sha256(json.dumps(task, sort_keys=True).encode()).hexdigest()[:16]
        directory = self.output_root / "raw" / key
        directory.mkdir(parents=True, exist_ok=True)
        status_path = directory / "status.json"
        if status_path.exists():
            saved = json.loads(status_path.read_text())
            measurement = directory / "measurement.json"
            if saved.get("status") != "completed" and measurement.exists():
                saved["status"] = "completed"
                saved["measurement"] = json.loads(measurement.read_text())
                status_path.write_text(json.dumps(saved, indent=2))
            return saved
        task = dict(task, output=str(directory / "measurement.json"))
        (directory / "task.json").write_text(json.dumps(task, indent=2))
        worker = Path(__file__).resolve().parents[3] / "chemistry_marginal_progress" / "source_code" / "validated" / "worker.py"
        env = dict(os.environ)
        for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
            env[name] = str(task["threads"])
        start = time.perf_counter()
        proc = subprocess.Popen([sys.executable, str(worker), str(directory / "task.json")], env=env,
                                stdout=(directory / "worker.log").open("w"), stderr=subprocess.STDOUT)
        peak = 0
        # Polling uses psutil when present, with a conservative process RSS.
        try:
            import psutil
            root = psutil.Process(proc.pid)
            while proc.poll() is None:
                try:
                    members = [root] + root.children(recursive=True)
                    peak = max(peak, sum(p.memory_info().rss for p in members if p.is_running()))
                except psutil.NoSuchProcess:
                    break
                if peak > self.memory_limit_bytes:
                    for child in root.children(recursive=True):
                        try:
                            child.kill()
                        except psutil.NoSuchProcess:
                            pass
                    try:
                        root.kill()
                    except psutil.NoSuchProcess:
                        pass
                    proc.wait()
                    result = {"status": "memory_limit"}
                    break
                time.sleep(.02)
            else:
                result = {"status": "completed" if proc.returncode == 0 else "failed"}
            if "result" not in locals():
                result = {"status": "completed" if proc.returncode == 0 else "failed"}
            if proc.returncode == 0 and (directory / "measurement.json").exists():
                result = {"status": "completed"}
        except Exception as exc:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            result = {"status": "failed", "error": repr(exc)}
        result.update(task=task, wall_seconds=time.perf_counter() - start,
                      aggregate_peak_rss_bytes=peak, output=str(directory))
        if result["status"] == "completed":
            result["measurement"] = json.loads(Path(task["output"]).read_text())
        status_path.write_text(json.dumps(result, indent=2))
        return result


def psutil_available(limit):
    try:
        import psutil
        return psutil.virtual_memory().available >= min(512 * 1024**2, limit // 16)
    except ImportError:
        return True
