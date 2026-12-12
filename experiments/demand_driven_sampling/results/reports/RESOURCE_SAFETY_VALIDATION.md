# DDS resource-accounting and execution-safety validation

Run date: 2026-12-12. Environment: repository `venv`, Python 3.13, `psutil 7.2.2`.

The focused DDS suite passed 19 tests. The retained chemistry DDS/scheduler regression suite passed 11 tests. Raw outputs are saved in `RESOURCE_SAFETY_TEST_OUTPUT.txt` and `VALIDATED_REGRESSION_TEST_OUTPUT.txt`.

The real integration used only H2O and H12, seed 7, and the four existing DDS variants. It reused only identity-matching completed numerical artifacts; no full benchmark campaign was run.

| workload / variant | solves | solver s | worker wall s | selection s | controller s | ingestion s | worker processor-hours | modeled completion s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| H2O / basic | 4 | 0.027909 | 5.221014 | 0.002054 | 0.000041 | 0.066666 | 0.001450 | 6.039776 |
| H2O / sampling | 4 | 0.027290 | 5.254128 | 0.001855 | 0.000028 | 0.059919 | 0.001459 | 5.816980 |
| H2O / batch | 4 | 0.026797 | 5.300660 | 0.001836 | 0.000023 | 0.061269 | 0.001472 | 5.864837 |
| H2O / full | 4 | 0.034658 | 5.435762 | 0.001824 | 0.000030 | 0.063653 | 0.002643 | 6.002319 |
| H12 / basic | 8 | 3.742096 | 14.842182 | 0.009915 | 0.000239 | 0.213054 | 0.004123 | 18.065390 |
| H12 / sampling | 8 | 3.836622 | 14.618783 | 0.009422 | 0.000095 | 0.206309 | 0.004061 | 16.334610 |
| H12 / batch | 6 | 3.303121 | 11.142116 | 0.007959 | 0.000094 | 0.203918 | 0.003095 | 12.774087 |
| H12 / full | 6 | 1.553802 | 9.471545 | 0.008581 | 0.000094 | 0.208880 | 0.006861 | 11.109100 |

The primary allocation metric is worker processor-hours. Solver processor-hours are retained separately. Worker wall time includes solver time; it is not reconstructed by subtracting solver time. Sample ingestion is recorded separately and included in the non-worker execution-overhead term used by the completion model.

The monitor polls every 0.02 seconds, includes the controller process and worker descendants, enforces the 8 GiB process-tree cap and a 512 MiB host-available reserve, and records memory termination separately from ordinary worker failure. A transient overshoot up to one polling interval is possible and is documented by the recorded polling interval.

No failed workers occurred in this H2O/H12 integration. The focused accounting test uses a failed 2-second worker result at four processors and verifies 8 allocated worker processor-seconds with null solver time.
