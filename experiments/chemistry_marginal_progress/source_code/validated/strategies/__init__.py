"""Strategy isolation: scoring never imports molecular or evaluation code."""
from importlib import import_module

NAMES=('fifo','stage_balanced','cpu_adaptive','qonductor_proxy','ibm_proxy','pollux_proxy','proposed')
SCORERS={name:import_module(f'{__name__}.{name}.policy').score for name in NAMES}
