"""Stage compatible records for the focused ten-strategy benchmark."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .prepare_workload_suite import OUT


WORKLOADS = ("hf_sto", "n2_stretched_sto", "c2h2_sto", "h12_sto")
SEEDS = (7, 11, 19)
STRATEGIES = (
    "tuned_fixed_allocation", "stage_balanced_allocation",
    "cpu_adaptive_fixed_sampling", "qonductor_inspired_allocation",
    "ibm_sqd_workflow_inspired", "pollux_progress_inspired",
    "dds_basic", "dds_sampling", "dds_batch", "dds_full",
)
# The historical set is the original seven, not the order used by the
# extended comparison registry.
OLD_STRATEGIES = (
    "tuned_fixed_allocation", "stage_balanced_allocation",
    "cpu_adaptive_fixed_sampling", "dds_basic", "dds_sampling",
    "dds_batch", "dds_full",
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    version = OUT / "baseline_comparison_focused_v1"
    target = version / "raw" / "benchmark"
    target_runs = target / "runs"
    target_runs.mkdir(parents=True, exist_ok=True)

    policy = OUT / "raw" / "frozen_policy.json"
    manifest = OUT / "reports" / "DDS_WORKLOAD_MANIFEST.json"
    worker = (Path(__file__).resolve().parents[3]
              / "experiments" / "chemistry_marginal_progress"
              / "source_code" / "validated" / "worker.py")
    hashes = {
        "policy_hash": sha256(policy),
        "worker_source_hash": sha256(worker),
        "manifest_hash": sha256(manifest),
    }
    wanted = {
        (workload, seed, strategy)
        for workload in WORKLOADS
        for seed in SEEDS
        for strategy in STRATEGIES
    }

    # Prefer the interrupted extended run, which may contain fresh numerical
    # results for new baselines, and fall back to the original historical run
    # tree for the seven compatible DDS records.
    sources = [
        OUT / "baseline_comparison_v1" / "raw" / "benchmark" / "runs",
        OUT / "raw" / "benchmark" / "runs",
    ]
    found = {}
    source_paths = {}
    for source_root in sources:
        if not source_root.exists():
            continue
        for path in sorted(source_root.glob("*.json")):
            try:
                record = json.loads(path.read_text())
            except (OSError, json.JSONDecodeError):
                continue
            identity = record.get("identity", {})
            key = (identity.get("workload"), int(identity.get("seed", -1)),
                   identity.get("strategy"))
            if identity.get("scenario") != "primary_10us" or key not in wanted:
                continue
            if any(identity.get(field) != value for field, value in hashes.items()):
                continue
            if record.get("execution_status") != "completed":
                continue
            # The first source is the interrupted extended run. Do not replace
            # a previously selected completed result with an older copy.
            if key in found:
                continue
            found[key] = record
            source_paths[key] = str(path)

    staged = []
    for key in sorted(found):
        record = dict(found[key])
        source = source_paths[key]
        identity = record["identity"]
        token = hashlib.sha256(json.dumps(
            identity, sort_keys=True
        ).encode()).hexdigest()[:20]
        destination = target_runs / f"{token}.json"
        reuse = dict(record.get("historical_reuse") or {})
        reuse.update({
            "source": source,
            "focused_scope_reuse": True,
            "validated_hashes": hashes,
        })
        record["historical_reuse"] = reuse
        destination.write_text(json.dumps(record, indent=2, allow_nan=False))
        staged.append({"key": key, "source": source, "destination": str(destination)})

    expected = len(wanted)
    historical_keys = {
        (workload, seed, strategy)
        for workload in WORKLOADS for seed in SEEDS
        for strategy in OLD_STRATEGIES
    }
    result = {
        "experiment": "focused_baseline_benchmark_v1",
        "scope": "hypothesis-driven selected workload benchmark",
        "workloads": list(WORKLOADS),
        "seeds": list(SEEDS),
        "strategies": list(STRATEGIES),
        "primary_expected": expected,
        "compatible_historical_expected": len(historical_keys),
        "staged_completed_records": len(staged),
        "staged_historical_strategy_records": len(set(found) & historical_keys),
        "staged_new_baseline_records": len(set(found) - historical_keys),
        "remaining_primary_records": expected - len(staged),
        "hashes": hashes,
        "preserved_broad_checkpoint_root": str(
            OUT / "baseline_comparison_v1" / "raw" / "benchmark"
        ),
        "staged_records": staged,
    }
    (version / "raw").mkdir(parents=True, exist_ok=True)
    (version / "raw" / "focused_scope.json").write_text(
        json.dumps(result, indent=2)
    )
    (version / "reports").mkdir(parents=True, exist_ok=True)
    (version / "reports" / "FOCUSED_SCOPE.md").write_text(
        "# Focused DDS baseline benchmark\n\n"
        "This is a hypothesis-driven, four-workload benchmark, not a comprehensive evaluation.\n\n"
        f"Primary scope: {len(WORKLOADS)} workloads × {len(SEEDS)} seeds × "
        f"{len(STRATEGIES)} strategies = {expected}.\n\n"
        f"Compatible records staged: {len(staged)}; remaining executions: "
        f"{expected - len(staged)}. Historical seven-strategy records expected: "
        f"{len(historical_keys)}.\n\n"
        "The interrupted broad benchmark remains under "
        "`results/baseline_comparison_v1` and was not deleted.\n"
    )
    print(json.dumps({k: result[k] for k in (
        "primary_expected", "compatible_historical_expected",
        "staged_completed_records", "staged_historical_strategy_records",
        "staged_new_baseline_records", "remaining_primary_records",
    )}, indent=2))


if __name__ == "__main__":
    main()
