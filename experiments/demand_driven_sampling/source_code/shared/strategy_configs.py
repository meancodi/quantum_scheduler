from dataclasses import replace
from .config import DDSConfig

BASE = DDSConfig()
DDS_BASIC = replace(BASE, adaptive_sampling=False, adaptive_batch=False, adaptive_cpu=False)
DDS_SAMPLING = replace(BASE, adaptive_sampling=True, adaptive_batch=False, adaptive_cpu=False)
DDS_BATCH = replace(BASE, adaptive_sampling=True, adaptive_batch=True, adaptive_cpu=False)
DDS_FULL = replace(BASE, adaptive_sampling=True, adaptive_batch=True, adaptive_cpu=True)
