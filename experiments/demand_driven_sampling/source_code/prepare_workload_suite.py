"""Prepare the DDS molecular workload catalog without running DDS strategies."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

import matplotlib.pyplot as plt
import psutil


ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parents[1] / "results"
SUITE = OUT / "raw" / "preparation_suite"
CHECKPOINTS = SUITE / "checkpoints"
WORKER = ROOT / "experiments" / "chemistry_marginal_progress" / "source_code" / "validated" / "worker.py"
MEMORY_LIMIT = 8 * 1024**3
HOST_RESERVE = 512 * 1024**2
SEEDS = [7, 11, 19, 23, 31]
SHOTS = 1_000_000


def chain(n, spacing):
    return "; ".join(f"H 0 0 {i * spacing:.8f}" for i in range(n))


def tetrahedral_ch4():
    a = 0.629118
    return "; ".join([
        "C 0 0 0", f"H {a} {a} {a}", f"H {a} {-a} {-a}",
        f"H {-a} {a} {-a}", f"H {-a} {-a} {a}",
    ])


def c2h2():
    return "C 0 0 -0.6015; C 0 0 0.6015; H 0 0 -1.6615; H 0 0 1.6615"


def c2h4():
    return ("C -0.6695 0 0; C 0.6695 0 0; "
            "H -1.2320 0.9400 0; H -1.2320 -0.9400 0; "
            "H 1.2320 0.9400 0; H 1.2320 -0.9400 0")


def workload(name, split, geometry, basis, active_orbitals=None, notes=""):
    return {
        "name": name, "split": split, "geometry": geometry, "basis": basis,
        "active_orbitals_requested": active_orbitals, "notes": notes,
    }


WORKLOADS = [
    workload("h2_sto", "development", chain(2, .74), "sto-3g"),
    workload("lih_sto", "development", "Li 0 0 0; H 0 0 1.595", "sto-3g"),
    workload("lih_stretched_sto", "development", "Li 0 0 0; H 0 0 2.3925", "sto-3g", notes="1.5x LiH equilibrium bond"),
    workload("beh2_sto", "development", "Be 0 0 0; H 0 1.326 0; H 0 -1.326 0", "sto-3g"),
    workload("h2o_sto", "development", "O 0 0 0; H 0.758 0.584 0; H -0.758 0.584 0", "sto-3g"),
    workload("co_sto", "development", "C 0 0 0; O 0 0 1.128", "sto-3g"),
    workload("h10_sto", "development", chain(10, 1.2), "sto-3g", notes="validated hydrogen-chain geometry"),
    workload("co_stretched_sto", "development", "C 0 0 0; O 0 0 1.692", "sto-3g", notes="1.5x CO equilibrium bond"),
    workload("h8_sto", "development", chain(8, 1.0), "sto-3g", notes="validated hydrogen-chain geometry"),
    workload("h2o_631", "development", "O 0 0 0; H 0.758 0.584 0; H -0.758 0.584 0", "6-31g"),
    workload("co_631", "development", "C 0 0 0; O 0 0 1.128", "6-31g", 14),
    workload("hf_sto", "held_out", "H 0 0 0; F 0 0 0.917", "sto-3g"),
    workload("hf_631", "held_out", "H 0 0 0; F 0 0 0.917", "6-31g"),
    workload("hf_stretched_sto", "held_out", "H 0 0 0; F 0 0 1.3755", "sto-3g", notes="1.5x HF equilibrium bond"),
    workload("nh3_sto", "held_out", "N 0 0 0.116; H 0 0.939 -0.272; H 0.813 -0.470 -0.272; H -0.813 -0.470 -0.272", "sto-3g"),
    workload("nh3_631", "held_out", "N 0 0 0.116; H 0 0.939 -0.272; H 0.813 -0.470 -0.272; H -0.813 -0.470 -0.272", "6-31g", 14),
    workload("ch4_sto", "held_out", tetrahedral_ch4(), "sto-3g"),
    workload("ch4_631", "held_out", tetrahedral_ch4(), "6-31g", 14),
    workload("n2_sto", "held_out", "N 0 0 -0.5488; N 0 0 0.5488", "sto-3g"),
    workload("n2_631", "held_out", "N 0 0 -0.5488; N 0 0 0.5488", "6-31g", 14),
    workload("n2_stretched_sto", "held_out", "N 0 0 -0.8232; N 0 0 0.8232", "sto-3g", notes="1.5x N2 equilibrium bond"),
    workload("co2_sto", "held_out", "O 0 0 -1.160; C 0 0 0; O 0 0 1.160", "sto-3g", 14),
    workload("co2_631", "held_out", "O 0 0 -1.160; C 0 0 0; O 0 0 1.160", "6-31g", 14),
    workload("c2h2_sto", "held_out", c2h2(), "sto-3g", 14),
    workload("c2h2_631", "held_out", c2h2(), "6-31g", 14),
    workload("c2h4_sto", "held_out", c2h4(), "sto-3g", 14),
    workload("c2h4_631", "held_out", c2h4(), "6-31g", 14),
    workload("h12_sto", "held_out", chain(12, 1.0), "sto-3g", notes="validated hydrogen-chain geometry"),
    workload("h14_sto", "held_out", chain(14, 1.0), "sto-3g", notes="validated hydrogen-chain geometry"),
]
ORDERED_WORKLOADS = [
    spec for spec in WORKLOADS if spec["basis"].lower() == "sto-3g"
] + [
    spec for spec in WORKLOADS if spec["basis"].lower() != "sto-3g"
]


def task_for(spec, cache):
    task = {
        "operation": "prepare", "protocol_version": "validated_prepare_v2",
        "name": spec["name"], "split": spec["split"], "geometry": spec["geometry"],
        "basis": spec["basis"], "cache": str(cache), "threads": 2,
        "memory_bytes": MEMORY_LIMIT, "memory_limit_bytes": MEMORY_LIMIT,
        "shots": SHOTS, "seeds": SEEDS,
    }
    if spec["active_orbitals_requested"] is not None:
        task["active_orbitals"] = spec["active_orbitals_requested"]
    return task


def execute(spec):
    cache = CHECKPOINTS / spec["name"]
    cache.mkdir(parents=True, exist_ok=True)
    task = task_for(spec, cache)
    key = hashlib.sha256(json.dumps(task, sort_keys=True).encode()).hexdigest()[:16]
    directory = SUITE / "raw" / key
    directory.mkdir(parents=True, exist_ok=True)
    status_path = directory / "status.json"
    if status_path.exists():
        saved = json.loads(status_path.read_text())
        if saved.get("status") != "completed":
            return saved
        if all((cache / f"samples_{seed}.npy").exists() for seed in SEEDS) and all(
                (cache / f"samples_{seed}.npy").stat().st_size > 0 for seed in SEEDS
        ) and (cache / "runtime.npz").exists() and (cache / "evaluation.json").exists():
            return saved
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
    termination_reason = None
    try:
        root = psutil.Process(proc.pid)
        while proc.poll() is None:
            try:
                members = [psutil.Process(os.getpid()), root] + root.children(recursive=True)
                members = {p.pid: p for p in members}
                peak = max(peak, sum(p.memory_info().rss for p in members.values() if p.is_running()))
            except psutil.NoSuchProcess:
                break
            if peak > MEMORY_LIMIT:
                status = "memory_limit"
                termination_reason = "process_tree_rss_exceeded_8_gib_limit"
            elif psutil.virtual_memory().available < HOST_RESERVE:
                status = "memory_limit"
                termination_reason = "host_available_memory_below_512_mib_reserve"
            if status == "memory_limit":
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
            time.sleep(.02)
    except Exception as exc:
        status = "failed"
        termination_reason = repr(exc)
        if proc.poll() is None:
            proc.kill()
    finally:
        proc.wait()
        log.close()
    if proc.returncode and status == "completed":
        status = "failed"
        termination_reason = f"worker_exit_{proc.returncode}"
    result = {
        "status": status, "task": task, "wall_seconds": time.perf_counter() - start,
        "aggregate_peak_rss_bytes": peak, "output": str(directory),
        "exit_code": proc.returncode, "termination_reason": termination_reason,
        "memory_limit_bytes": MEMORY_LIMIT, "host_memory_reserve_bytes": HOST_RESERVE,
        "poll_interval_seconds": .02,
    }
    measurement = Path(task["output"])
    if status == "completed" and measurement.exists():
        result["measurement"] = json.loads(measurement.read_text())
    status_path.write_text(json.dumps(result, indent=2))
    return result


def summarize(rows):
    report_dir = OUT / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "DDS_WORKLOAD_MANIFEST.json").write_text(json.dumps({
        "shots": SHOTS, "seeds": SEEDS, "memory_limit_bytes": MEMORY_LIMIT,
        "host_memory_reserve_bytes": HOST_RESERVE, "workloads": ORDERED_WORKLOADS,
    }, indent=2))
    (report_dir / "DDS_WORKLOAD_SUMMARY.json").write_text(json.dumps(rows, indent=2, allow_nan=False))
    fields = ["name", "split", "basis", "status", "active_mode", "total_orbitals", "active_orbitals",
              "total_electrons", "active_electrons", "frozen_orbitals", "determinant_dimension",
              "reference_energy", "reference_method", "hartree_fock_orbital_gap",
              "preparation_seconds", "sample_generation_seconds", "preparation_peak_memory_bytes"]
    with (report_dir / "DDS_WORKLOAD_SUMMARY.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader()
        for row in rows: writer.writerow({field: row.get(field) for field in fields})
    complete = [row for row in rows if row["status"] == "completed"]
    labels = [row["name"] for row in complete]
    dims = [row["determinant_dimension"] for row in complete]
    memory = [row["preparation_peak_memory_bytes"] / 2**30 for row in complete]
    plt.figure(figsize=(14, 5)); plt.bar(labels, dims); plt.yscale("log"); plt.xticks(rotation=75, ha="right")
    plt.ylabel("Theoretical determinant dimension (log scale)"); plt.tight_layout()
    plt.savefig(OUT / "images" / "dds_workload_determinant_dimension.png", dpi=160); plt.close()
    plt.figure(figsize=(14, 5)); plt.bar(labels, memory); plt.xticks(rotation=75, ha="right")
    plt.ylabel("Preparation peak RSS (GiB)"); plt.tight_layout()
    plt.savefig(OUT / "images" / "dds_workload_preparation_memory.png", dpi=160); plt.close()
    md = ["# DDS molecular workload preparation", "", f"Completed {len(complete)} / {len(rows)} planned workloads.", "",
          "No DDS strategy or benchmark was executed. Samples were generated by the validated physical-state worker.", "",
          "| Workload | Basis | Status | Active orbitals | Determinants | Prep s | Peak GiB |", "|---|---|---|---:|---:|---:|---:|"]
    for row in rows:
        md.append(f"| {row['name']} | {row['basis']} | {row['status']} | {row.get('active_orbitals')} | {row.get('determinant_dimension')} | {row.get('preparation_seconds')} | {((row.get('preparation_peak_memory_bytes') or 0) / 2**30):.3f} |")
    (report_dir / "DDS_WORKLOAD_SUMMARY.md").write_text("\n".join(md) + "\n")


def main():
    OUT.mkdir(parents=True, exist_ok=True); (OUT / "images").mkdir(parents=True, exist_ok=True)
    requested = set(sys.argv[1:])
    workload_list = [spec for spec in ORDERED_WORKLOADS if not requested or spec["name"] in requested]
    rows = []
    existing_summary = OUT / "reports" / "DDS_WORKLOAD_SUMMARY.json"
    if requested and existing_summary.exists():
        rows = [row for row in json.loads(existing_summary.read_text()) if row.get("name") not in requested]
    for index, spec in enumerate(workload_list, 1):
        result = execute(spec)
        measurement = result.get("measurement", {})
        reference = {}
        cache = CHECKPOINTS / spec["name"]
        if (cache / "evaluation.json").exists():
            reference = json.loads((cache / "evaluation.json").read_text())
        row = {
            "name": spec["name"], "split": spec["split"], "basis": spec["basis"],
            "geometry": spec["geometry"], "notes": spec["notes"], "status": result["status"],
            "error": result.get("termination_reason"), "preparation_peak_memory_bytes": result.get("aggregate_peak_rss_bytes"),
            "preparation_wall_seconds": result.get("wall_seconds"),
            "active_mode": measurement.get("active_mode"), "total_orbitals": measurement.get("total_orbitals"),
            "active_orbitals": measurement.get("active_orbitals"), "total_electrons": measurement.get("total_electrons"),
            "active_electrons": measurement.get("active_electrons"), "frozen_orbitals": measurement.get("frozen_orbitals"),
            "determinant_dimension": measurement.get("valid_space"), "reference_energy": reference.get("energy"),
            "reference_method": reference.get("method"), "reference_exact": reference.get("exact_within_basis"),
            "hartree_fock_orbital_gap": measurement.get("hartree_fock_orbital_gap"),
            "preparation_seconds": measurement.get("preparation_seconds"),
            "sample_generation_seconds": sum(item.get("seconds", 0.0) for item in measurement.get("sampling", [])),
            "sample_counts": {str(item.get("seed")): item.get("shots") for item in measurement.get("sampling", [])},
            "checkpoint": str(cache), "raw_status": result.get("output"),
        }
        rows.append(row)
        print(json.dumps({"completed": index, "total": len(workload_list), "name": spec["name"],
                          "status": row["status"], "dimension": row["determinant_dimension"],
                          "preparation_seconds": row["preparation_seconds"],
                          "peak_memory_bytes": row["preparation_peak_memory_bytes"]}), flush=True)
        summarize(rows)
    summarize(rows)


if __name__ == "__main__":
    main()
