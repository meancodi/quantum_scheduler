# Presentation summary

The primary isolated contribution is controlled: DDS-FIFO, DDS-Fair and DDS-CMP share the unchanged DDS Full intra-job traces. Any differences among them arise from inter-job ordering and admission. The final answer must use the raw aggregate table rather than assuming DDS-CMP wins; HF is retained as a negative-control workload and all censored thresholds remain visible.

In the completed replay, DDS variants attain 16/16 jobs at 1.6 mHa versus 6/16 for Fixed FIFO, Stage-Balanced and CPU-Adaptive. DDS-CMP is not the best global scheduler: its mean makespan is 30.598 s versus 29.101 s for DDS-FIFO and 28.540 s for DDS-Fair.