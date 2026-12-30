"""Independent blind liveness & revision-aware acceptance suite (M8 Liveness v1)."""

PROTOCOL_VERSION = "m8_phase_b_liveness_v1"
SUPPORTED_VARIANTS = ("baseline", "candidate")
MIN_WRITES_PER_VARIANT = 30
MAX_WRITES_PER_VARIANT = 40
MIN_QA_PROBES = 25
MAX_QA_PROBES = 32
DEFAULT_POLL_TIMEOUT_SECONDS = 240.0
