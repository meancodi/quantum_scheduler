# Focused per-workload comparison

Each attainment cell is successful jobs / three seeds at the stated exact-FCI threshold. Completion is the median modeled completion time among the workload's primary runs.

| Workload | Strategy | 1.6 mHa | 5 mHa | 10 mHa | 25 mHa | 50 mHa | Median time (s) |
|---|---|---:|---:|---:|---:|---:|---:|
| c2h2_sto | tuned_fixed_allocation | 0/3 | 3/3 | 3/3 | 3/3 | 3/3 | 2.667 |
| c2h2_sto | stage_balanced_allocation | 0/3 | 3/3 | 3/3 | 3/3 | 3/3 | 2.667 |
| c2h2_sto | cpu_adaptive_fixed_sampling | 0/3 | 3/3 | 3/3 | 3/3 | 3/3 | 8.235 |
| c2h2_sto | qonductor_inspired_allocation | 1/3 | 3/3 | 3/3 | 3/3 | 3/3 | 57.725 |
| c2h2_sto | ibm_sqd_workflow_inspired | 1/3 | 3/3 | 3/3 | 3/3 | 3/3 | 65.577 |
| c2h2_sto | pollux_progress_inspired | 1/3 | 3/3 | 3/3 | 3/3 | 3/3 | 64.119 |
| c2h2_sto | dds_basic | 2/3 | 3/3 | 3/3 | 3/3 | 3/3 | 20.240 |
| c2h2_sto | dds_sampling | 2/3 | 3/3 | 3/3 | 3/3 | 3/3 | 16.234 |
| c2h2_sto | dds_batch | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 14.203 |
| c2h2_sto | dds_full | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 13.241 |
| h12_sto | tuned_fixed_allocation | 0/3 | 2/3 | 3/3 | 3/3 | 3/3 | 2.927 |
| h12_sto | stage_balanced_allocation | 0/3 | 2/3 | 3/3 | 3/3 | 3/3 | 2.899 |
| h12_sto | cpu_adaptive_fixed_sampling | 0/3 | 2/3 | 3/3 | 3/3 | 3/3 | 13.131 |
| h12_sto | qonductor_inspired_allocation | 0/3 | 3/3 | 3/3 | 3/3 | 3/3 | 69.239 |
| h12_sto | ibm_sqd_workflow_inspired | 0/3 | 3/3 | 3/3 | 3/3 | 3/3 | 95.069 |
| h12_sto | pollux_progress_inspired | 0/3 | 3/3 | 3/3 | 3/3 | 3/3 | 99.106 |
| h12_sto | dds_basic | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 58.113 |
| h12_sto | dds_sampling | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 40.938 |
| h12_sto | dds_batch | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 34.873 |
| h12_sto | dds_full | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 28.507 |
| hf_sto | tuned_fixed_allocation | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 2.580 |
| hf_sto | stage_balanced_allocation | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 2.543 |
| hf_sto | cpu_adaptive_fixed_sampling | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 2.517 |
| hf_sto | qonductor_inspired_allocation | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 22.063 |
| hf_sto | ibm_sqd_workflow_inspired | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 20.611 |
| hf_sto | pollux_progress_inspired | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 20.478 |
| hf_sto | dds_basic | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 2.932 |
| hf_sto | dds_sampling | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 2.921 |
| hf_sto | dds_batch | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3.094 |
| hf_sto | dds_full | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3.103 |
| n2_stretched_sto | tuned_fixed_allocation | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 2.665 |
| n2_stretched_sto | stage_balanced_allocation | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 2.624 |
| n2_stretched_sto | cpu_adaptive_fixed_sampling | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 6.778 |
| n2_stretched_sto | qonductor_inspired_allocation | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 55.570 |
| n2_stretched_sto | ibm_sqd_workflow_inspired | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 56.340 |
| n2_stretched_sto | pollux_progress_inspired | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 54.971 |
| n2_stretched_sto | dds_basic | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 8.307 |
| n2_stretched_sto | dds_sampling | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 7.346 |
| n2_stretched_sto | dds_batch | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 8.403 |
| n2_stretched_sto | dds_full | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 8.278 |