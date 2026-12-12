# Intra-workload DDS baselines

Implemented tuned fixed allocation, stage-balanced allocation, and CPU-adaptive fixed sampling.

Stage-balanced choices are selected offline from development characterization records using logarithmic stage imbalance with completion-time tie-breaking. Runtime policies receive only the selected allocation; references are not runtime inputs.

Smoke workloads: H2O/STO-3G, LiH/STO-3G, H8/STO-3G, seed 7. All records use the shared history and cumulative resource snapshot schema.
