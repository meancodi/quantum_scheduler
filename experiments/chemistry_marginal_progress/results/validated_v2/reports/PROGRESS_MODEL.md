# Progress model

Best-so-far improvement is max(0, old_best - new_energy); energy deterioration earns zero. The first observation has zero observed improvement. NNLS predicts nonnegative improvement from log shot expansion and log batch expansion, using paired H8 transitions only. No true energy error or reference enters prediction. Gain is normalized by a fixed 1.6 mHa scale.

| Held-out metric | Value |
|---|---|
| Gain MAE Ha | 0.023378851376486084 |
| Gain RMSE Ha | 0.03593866784174155 |
| Utility rank correlation | 0.68660791837038 |

Utility is predicted gain / 0.0016 divided by modeled added quantum time plus a weighted classical processor-second cost. The coefficient is a resource exchange preference, not an assertion that quantum seconds equal CPU-seconds. Cost weights 0.1,1,10 are evaluated on tuning workloads. Aging adds one utility unit per second; exploratory subspace bonuses occur every third observed step. Combined-progress ablation adds unseen mass weighted shot expansion. These choices do not establish optimality.

Measured indicators include unique valid configurations, selected configurations, actual determinant dimension, duplicate ratio, observed subspace probability mass, entropy, singleton/shot unseen-mass estimate, occupations and energy. Configuration saturation alone does not prove energy convergence. Residuals, uncertainty-aware stopping, chemistry-aware size covariates and calibrated unseen-mass uncertainty remain limitations.
