"""Final small independent paired holdout suite (M8 Field v1)."""

PROTOCOL_VERSION = "m8_phase_b_field_v1"
SUPPORTED_VARIANTS = ("baseline", "candidate")
MIN_WRITES_PER_VARIANT = 24
MAX_WRITES_PER_VARIANT = 30
MIN_QA_PROBES = 20
MAX_QA_PROBES = 26
DEFAULT_POLL_TIMEOUT_SECONDS = 240.0
