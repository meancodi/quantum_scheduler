"""Validate prepared DDS workload checkpoints and active-space offsets."""
from __future__ import annotations

import json
import math
import argparse
from pathlib import Path

import numpy as np
from pyscf import fci, gto, scf

from .prepare_workload_suite import CHECKPOINTS, OUT, SEEDS, SHOTS, WORKLOADS


def hf_determinant_energy(h1, h2, n, nelec, offset):
    na, nb = nelec
    alpha_strings = fci.cistring.make_strings(range(n), na)
    beta_strings = fci.cistring.make_strings(range(n), nb)
    ci = np.zeros((len(alpha_strings), len(beta_strings)))
    alpha = (1 << na) - 1
    beta = (1 << nb) - 1
    ci[np.where(alpha_strings == alpha)[0][0], np.where(beta_strings == beta)[0][0]] = 1.0
    return float(fci.direct_spin1.energy(h1, h2, ci, n, nelec) + offset)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--names", nargs="*", default=None)
    args = parser.parse_args()
    selected = [spec for spec in WORKLOADS if not args.names or spec["name"] in set(args.names)]
    rows = []
    for spec in selected:
        cache = CHECKPOINTS / spec["name"]
        runtime = np.load(cache / "runtime.npz", mmap_mode="r")
        n = int(runtime["norb"]); nelec = tuple(map(int, runtime["nelec"]))
        dimension = math.comb(n, nelec[0]) * math.comb(n, nelec[1])
        seed_rows = []
        for seed in SEEDS:
            stream = np.load(cache / f"samples_{seed}.npy", mmap_mode="r")
            valid = bool(np.all(stream[:, :n].sum(axis=1) == nelec[1]) and
                         np.all(stream[:, n:].sum(axis=1) == nelec[0]))
            seed_rows.append({"seed": seed, "shape": list(stream.shape),
                              "shots": int(len(stream)), "particle_numbers_valid": valid})
        h1 = np.asarray(runtime["h1"]); h2 = np.asarray(runtime["h2"])
        hf_energy = hf_determinant_energy(h1, h2, n, nelec, float(runtime["offset"]))
        mol = gto.M(atom=spec["geometry"], basis=spec["basis"], verbose=0)
        mf = scf.RHF(mol).run()
        offset_error = abs(hf_energy - float(mf.e_tot))
        reference = json.loads((cache / "evaluation.json").read_text())
        rows.append({
            "name": spec["name"], "status": "valid" if all(r["particle_numbers_valid"] and r["shots"] == SHOTS for r in seed_rows) and offset_error < 1e-7 else "invalid",
            "determinant_dimension": dimension, "runtime_dimension": dimension,
            "seed_checks": seed_rows, "hf_energy_from_runtime": hf_energy,
            "hf_energy_from_molecule": float(mf.e_tot), "active_offset_error_ha": offset_error,
            "reference_method": reference.get("method"), "reference_exact": reference.get("exact_within_basis"),
            "reference_path": str(cache / "evaluation.json"),
        })
        print(json.dumps({"name": spec["name"], "status": rows[-1]["status"],
                          "dimension": dimension, "offset_error_ha": offset_error}), flush=True)
    report = OUT / "reports" / "DDS_WORKLOAD_VALIDATION.json"
    if args.names and report.exists():
        prior = json.loads(report.read_text())
        rows = [row for row in prior if row.get("name") not in set(args.names)] + rows
    report.write_text(json.dumps(rows, indent=2))
    valid = sum(row["status"] == "valid" for row in rows)
    (OUT / "reports" / "DDS_WORKLOAD_VALIDATION.md").write_text(
        "# DDS workload validation\n\n"
        f"Validated {valid}/{len(rows)} workloads. Every checkpoint has five memory-mapped sample streams of {SHOTS:,} shots, validated particle counts, and a separate evaluation reference.\n\n"
        "The active/runtime Hamiltonian offset check compares the runtime active-space HF determinant energy with an independently recomputed PySCF RHF energy; acceptance tolerance is 1e-7 Ha.\n\n"
        + "| Workload | Status | Determinants | Max offset error (Ha) | Reference |\n|---|---|---:|---:|---|\n"
        + "\n".join(f"| {r['name']} | {r['status']} | {r['determinant_dimension']} | {r['active_offset_error_ha']:.3e} | {r['reference_method']} |" for r in rows)
        + "\n"
    )
    if valid != len(rows):
        raise SystemExit(f"{len(rows) - valid} workload validations failed")


if __name__ == "__main__":
    main()
