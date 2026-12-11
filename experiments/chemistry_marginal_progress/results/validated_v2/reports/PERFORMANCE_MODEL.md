# Performance model

OLS predicts log solve seconds from log shots, log requested batch and log processors. Fit uses H8 only. This interpretable baseline lacks determinant dimension and molecular descriptors, so extrapolation to larger molecules is poor by design rather than hidden through refitting.

| Held-out metric | Value |
|---|---|
| Cost MAE s | 0.8981392914625412 |
| Cost RMSE s | 2.310625224483097 |

Full predictions are in processed/predictions.json. Worker launch, sampling postprocessing and simulator preparation are excluded from the cost regression and modeled scheduler; this limits end-to-end interpretation. CPU time has OS quantization for short solves. Configured threads are limits, not proof of utilization.
