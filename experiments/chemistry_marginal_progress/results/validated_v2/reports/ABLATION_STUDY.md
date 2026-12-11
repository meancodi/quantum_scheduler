# Ablation study

| Policy | Modeled makespan s | Mean error mHa | Processor-s | 1.6 mHa hits / 10 |
|---|---|---|---|---|
| fifo | 2.3322 | 1.4656 | 0.3376 | 9 |
| stage_balanced | 2.3182 | 1.4656 | 0.8720 | 9 |
| cpu_adaptive | 2.4983 | 1.4656 | 0.7924 | 9 |
| qonductor_proxy | 2.2381 | 1.4656 | 0.4794 | 9 |
| ibm_proxy | 2.4526 | 1.4656 | 0.7896 | 9 |
| pollux_proxy | 2.3322 | 1.4656 | 0.3376 | 9 |
| proposed | 2.3182 | 1.4656 | 0.8720 | 9 |
| energy_only | 2.3182 | 1.4656 | 0.8720 | 9 |
| configuration_only | 2.4124 | 1.4656 | 0.7302 | 9 |
| combined | 2.3182 | 1.4656 | 0.8720 | 9 |
| no_shots | 2.2381 | 1.4656 | 0.4794 | 9 |
| no_batch | 2.3322 | 1.4656 | 0.3376 | 9 |
| no_processors | 2.3182 | 1.4656 | 0.8720 | 9 |
| no_global | 2.3182 | 1.4656 | 0.8720 | 9 |
| no_fairness | 2.3182 | 1.4656 | 0.8720 | 9 |
| no_exploration | 2.3182 | 1.4656 | 0.8720 | 9 |
| no_predictor | 2.3182 | 1.4656 | 0.8720 | 9 |

Energy-only, configuration-only, combined, fixed shots, fixed batch, fixed processors, no global selection, no fairness, no exploration, and no predictive cost are compared against the complete policy. Fixed batch uses 2000; fixed processors uses 2; fixed shots uses 100k. These restrict the measured action set, so unavailable Cartesian combinations are not invented. Component benefits must be read jointly with target success rates. Unchanged outcomes mean the component was inactive or ineffective in this finite grid, not proof that it is universally unnecessary.
