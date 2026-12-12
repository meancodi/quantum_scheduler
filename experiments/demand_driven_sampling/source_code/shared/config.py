from dataclasses import dataclass


@dataclass(frozen=True)
class DDSConfig:
    initial_batch: int = 100
    initial_shots: int = 1000
    alpha: float = 1.5
    min_chunk: int = 500
    max_chunk: int = 10000
    max_shots: int = 1_000_000
    max_iterations: int = 30
    high_progress_mha: float = 5.0
    moderate_progress_mha: float = 1.0
    negligible_progress_mha: float = 0.1
    low_discovery_rate: float = 0.001
    stagnation_window: int = 3
    saturation_window: int = 3
    diagnostic_shots: int = 10000
    cpu_penalty: float = 0.25
    cpu_choices: tuple = (1, 2, 4, 8, 16)
    memory_limit_bytes: int = 8 * 1024**3
    adaptive_sampling: bool = True
    adaptive_batch: bool = True
    adaptive_cpu: bool = True
