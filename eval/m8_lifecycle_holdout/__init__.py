"""Fresh Phase B holdout black-box lifecycle suite (M8 Holdout v1)."""

PROTOCOL_VERSION = "m8_phase_b_holdout_v1"
SUPPORTED_VARIANTS = ("baseline", "candidate")
MIN_WRITES_PER_VARIANT = 16
MAX_WRITES_PER_VARIANT = 20
MIN_QA_PROBES = 12
MAX_QA_PROBES = 16
DEFAULT_POLL_TIMEOUT_SECONDS = 240.0
