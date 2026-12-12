# Accuracy-matched comparison

Censored jobs remain in every denominator. Resource differences are baseline minus DDS Full and are computed only for mutually successful pairs; missing mutual pairs are not treated as zero cost.

### 1.6 mHa

| Baseline | DDS successes | Baseline successes | Mutual pairs | Δ shots | Δ completion (s) | Δ processor-hours |
|---|---:|---:|---:|---:|---:|---:|
| tuned_fixed_allocation | 12/12 | 6/12 | 6 | 84846.0 | -1.1108455500025494 | 0.0017502463750037754 |
| stage_balanced_allocation | 12/12 | 6/12 | 6 | 84846.0 | -1.0943083000047673 | 0.0017035470972203055 |
| cpu_adaptive_fixed_sampling | 12/12 | 6/12 | 6 | 84846.0 | -0.017753400000231068 | -0.00018051473611042945 |
| qonductor_inspired_allocation | 12/12 | 7/12 | 7 | -1599 | 2.087116100032648 | 0.0015225017777781126 |
| ibm_sqd_workflow_inspired | 12/12 | 7/12 | 7 | -11599 | 0.7954795000042463 | 3.1476777778354696e-05 |
| pollux_progress_inspired | 12/12 | 7/12 | 7 | -11599 | 0.6596482000168846 | -0.00020904672221958107 |
| dds_basic | 12/12 | 11/12 | 11 | 291 | 2.244255999998006 | -0.001165265611109337 |
| dds_sampling | 12/12 | 11/12 | 11 | 0 | 1.8436650999890176 | -0.001168144777775524 |
| dds_batch | 12/12 | 12/12 | 12 | 0.0 | 0.29873460001908825 | -0.002446991444441867 |

### 5 mHa

| Baseline | DDS successes | Baseline successes | Mutual pairs | Δ shots | Δ completion (s) | Δ processor-hours |
|---|---:|---:|---:|---:|---:|---:|
| tuned_fixed_allocation | 12/12 | 11/12 | 11 | 66723 | -2.5199599000067 | 0.001091089277781268 |
| stage_balanced_allocation | 12/12 | 11/12 | 11 | 66723 | -2.686277500006884 | 0.0009408593888909104 |
| cpu_adaptive_fixed_sampling | 12/12 | 11/12 | 11 | 66723 | -0.25296070000054893 | -2.3032499989817973e-06 |
| qonductor_inspired_allocation | 12/12 | 12/12 | 12 | -7101.5 | 5.815549899997489 | 0.003035862972220558 |
| ibm_sqd_workflow_inspired | 12/12 | 12/12 | 12 | -17101.5 | 1.7122812499991387 | -0.00026594468055413426 |
| pollux_progress_inspired | 12/12 | 12/12 | 12 | -14601.5 | 2.595857650010509 | -0.00015100344444413653 |
| dds_basic | 12/12 | 12/12 | 12 | -16541.5 | 0.8951488999900268 | -0.0011424294305571593 |
| dds_sampling | 12/12 | 12/12 | 12 | -16913.5 | 0.7354930500049113 | -0.0011662054305553384 |
| dds_batch | 12/12 | 12/12 | 12 | 0.0 | 0.17781300001115596 | -0.0013537993472234828 |

### 10 mHa

| Baseline | DDS successes | Baseline successes | Mutual pairs | Δ shots | Δ completion (s) | Δ processor-hours |
|---|---:|---:|---:|---:|---:|---:|
| tuned_fixed_allocation | 12/12 | 12/12 | 12 | 78966.0 | -2.4949399499894973 | 0.0007609342222248314 |
| stage_balanced_allocation | 12/12 | 12/12 | 12 | 78966.0 | -2.5118084999924797 | 0.0006800207777814648 |
| cpu_adaptive_fixed_sampling | 12/12 | 12/12 | 12 | 78966.0 | 1.1719188499976818 | 4.007361110577954e-06 |
| qonductor_inspired_allocation | 12/12 | 12/12 | 12 | -1033.5 | 4.029752350010184 | 0.0012994511388903147 |
| ibm_sqd_workflow_inspired | 12/12 | 12/12 | 12 | -8638.5 | 0.4540791999981768 | -0.000834457569441535 |
| pollux_progress_inspired | 12/12 | 12/12 | 12 | -7534.0 | 0.5864517000045292 | -0.0006071746111087527 |
| dds_basic | 12/12 | 12/12 | 12 | -3420.5 | 0.11440915000457608 | -0.0008989773888859215 |
| dds_sampling | 12/12 | 12/12 | 12 | -3483.5 | 0.03857254999456927 | -0.0009021500277746478 |
| dds_batch | 12/12 | 12/12 | 12 | 0.0 | 0.09120555001572939 | -0.0011046271388856137 |

### 25 mHa

| Baseline | DDS successes | Baseline successes | Mutual pairs | Δ shots | Δ completion (s) | Δ processor-hours |
|---|---:|---:|---:|---:|---:|---:|
| tuned_fixed_allocation | 12/12 | 12/12 | 12 | 97579.0 | 0.5003733500004665 | 0.0022919805138922637 |
| stage_balanced_allocation | 12/12 | 12/12 | 12 | 97579.0 | 0.46571009999819857 | 0.002297078125000856 |
| cpu_adaptive_fixed_sampling | 12/12 | 12/12 | 12 | 97579.0 | 1.1259677500040561 | -3.6265138881693315e-06 |
| qonductor_inspired_allocation | 12/12 | 12/12 | 12 | 1079.0 | 0.5154682499948313 | 2.2244402778394742e-05 |
| ibm_sqd_workflow_inspired | 12/12 | 12/12 | 12 | 618.0 | 0.4558452000018063 | -5.539070833189422e-05 |
| pollux_progress_inspired | 12/12 | 12/12 | 12 | 5000.0 | 0.23834100000232872 | -5.034583332417234e-06 |
| dds_basic | 12/12 | 12/12 | 12 | 0.0 | 0.012712249997125724 | -0.00018834193055479565 |
| dds_sampling | 12/12 | 12/12 | 12 | 0.0 | 0.013309050002135336 | -0.00017779423611096314 |
| dds_batch | 12/12 | 12/12 | 12 | 0.0 | 0.0051910000074713025 | -0.0001919105694438864 |

### 50 mHa

| Baseline | DDS successes | Baseline successes | Mutual pairs | Δ shots | Δ completion (s) | Δ processor-hours |
|---|---:|---:|---:|---:|---:|---:|
| tuned_fixed_allocation | 12/12 | 12/12 | 12 | 99000.0 | 1.2473331000057806 | 0.002696631319447281 |
| stage_balanced_allocation | 12/12 | 12/12 | 12 | 99000.0 | 1.2416708000021026 | 0.002683367277775991 |
| cpu_adaptive_fixed_sampling | 12/12 | 12/12 | 12 | 99000.0 | 1.1769444000021758 | 0.0001728020972223021 |
| qonductor_inspired_allocation | 12/12 | 12/12 | 12 | 0.0 | 0.3169851999991806 | 6.068601388859758e-05 |
| ibm_sqd_workflow_inspired | 12/12 | 12/12 | 12 | 0.0 | 0.20352339999772084 | 3.249941666733016e-05 |
| pollux_progress_inspired | 12/12 | 12/12 | 12 | 5000.0 | 0.23834100000232872 | 2.8022736110971084e-05 |
| dds_basic | 12/12 | 12/12 | 12 | 0.0 | -0.01363004999984696 | -3.6854722217564517e-06 |
| dds_sampling | 12/12 | 12/12 | 12 | 0.0 | -0.0003490999988571275 | -2.999861111068928e-06 |
| dds_batch | 12/12 | 12/12 | 12 | 0.0 | -0.005768999999418156 | -1.468013888875747e-06 |