# Accuracy-first SQD validation

Run from repository root:

```powershell
.\venv\Scripts\python.exe experiments\accuracy_first\source_code\validate.py
```

Requires ffsim 0.0.86 (installed in the repository virtual environment).
This experiment uses CCSD-derived UCJ amplitudes and particle-conserving ffsim
simulation. FCI is performed independently after SQD for evaluation.
Raw results are in `results/raw/validation.json`.

Status: phase 1 validation only. Larger workload characterization, resource
guards, scheduler replacement, baselines and final comparisons are incomplete.
