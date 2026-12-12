# Baseline audit

The historical DDS benchmark was audited from `raw/benchmark/consolidated.csv`, not a truncated extraction. It contains **9450 threshold rows**, **1890 unique run/scenario identities**, **3150 primary rows**, and the expected **630** primary rows for the original seven strategies. Threshold counts are {'0.0016': 1890, '0.005': 1890, '0.01': 1890, '0.025': 1890, '0.05': 1890}. The stored completeness report confirms 3466 completed numerical solves and no failed records.

The original seven strategies have complete workload/seed primary coverage. A CSV identity appears once per scenario and is expanded to five threshold rows; this is not a duplicate numerical run. Exact and approximate reference rows are balanced at {'False': 4725, 'True': 4725}. Empty fields remain visible in the CSV audit and are not treated as failed runs.

The three new baselines were absent from the historical benchmark and require 270 fresh primary jobs.

## Existing baseline findings

Tuned fixed allocation is a single offline-selected allocation. Stage-balanced is also a fixed allocation selected from development characterization. CPU-adaptive fixed sampling fixes the shot budget but expands nested spaces and selects processors from the CPU profile; therefore it is not a purely CPU-only adaptation. The four DDS variants remain unchanged.
