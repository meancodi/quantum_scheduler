# SQD profiling report

Generated from the executed local measurements in `results/raw/`.

## Environment

- Platform: Windows-11-10.0.26300-SP0
- Python: 3.13.14
- Logical CPUs visible: 24
- CPU execution; no quantum hardware or cloud service.

## Correctness

The H2 correctness run matched the PySCF FCI reference in total-energy convention. Reference energy and error are stored only in `results/raw/evaluation_only.json`.

## Sample-count scaling

| Shots | Unique | Duplicates | Classical seconds |
|---:|---:|---:|---:|
| 100 | 16 | 84 | 0.003324 |
| 500 | 16 | 484 | 0.003621 |
| 1000 | 16 | 984 | 0.004393 |
| 2000 | 16 | 1984 | 0.007836 |
| 5000 | 16 | 4984 | 0.007551 |

The small H2 sample space saturates quickly: additional shots mostly become duplicates. This is a measured observation for this workload, not a general molecular conclusion.

## Batch-size scaling

| Requested batch | Determinant dimension | Classical seconds |
|---:|---:|---:|
| 50 | 16 | 0.004094 |
| 100 | 16 | 0.004151 |
| 200 | 16 | 0.003849 |
| 500 | 16 | 0.003863 |

## CPU scaling

| Allocated threads | Classical seconds | Process CPU seconds | RSS bytes |
|---:|---:|---:|---:|
| 1 | 0.003729 | 0.015625 | 248811520 |
| 2 | 0.004431 | 0.000000 | 248885248 |
| 4 | 0.004178 | 0.000000 | 248889344 |

CPU time is process aggregate time. Values above 100% utilization indicate multiple native numerical threads during the interval; they are not physical-core guarantees.

## Concurrent workloads

Two fixed jobs were executed in a ThreadPoolExecutor; measured concurrent wall time was 0.205951 seconds. This is a fixed-concurrency experiment, not a scheduler.

## Limitations

Peak RSS is sampled before and after each call, not continuously. Invalid-configuration counts, unseen probability mass, occupation convergence, eigensolver residuals, and true marginal energy improvement are not exposed by this minimal addon call and are reported as unavailable rather than fabricated.

## Plots

Plots are in `results/images/`.
