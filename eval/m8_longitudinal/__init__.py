"""Longitudinal generalization & safety Phase B suite (M8 Longitudinal v1)."""

PROTOCOL_VERSION = "m8_phase_b_longitudinal_v1"
SUPPORTED_VARIANTS = ("baseline", "candidate")
MIN_WRITES_PER_VARIANT = 30
MAX_WRITES_PER_VARIANT = 40
MIN_QA_PROBES = 20
MAX_QA_PROBES = 28
DEFAULT_POLL_TIMEOUT_SECONDS = 240.0
