"""Resilience & generalization Phase B black-box suite (M8 Resilience v1)."""

PROTOCOL_VERSION = "m8_phase_b_resilience_v1"
SUPPORTED_VARIANTS = ("baseline", "candidate")
MIN_WRITES_PER_VARIANT = 25
MAX_WRITES_PER_VARIANT = 32
MIN_QA_PROBES = 18
MAX_QA_PROBES = 25
DEFAULT_POLL_TIMEOUT_SECONDS = 240.0
