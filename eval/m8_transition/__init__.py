"""Counterfactual Phase B state-transition black-box evaluation suite (M8 Transition v1)."""

PROTOCOL_VERSION = "m8_phase_b_transition_v1"
SUPPORTED_VARIANTS = ("baseline", "candidate")
MIN_WRITES_PER_VARIANT = 20
MAX_WRITES_PER_VARIANT = 28
MIN_QA_PROBES = 14
MAX_QA_PROBES = 20
DEFAULT_POLL_TIMEOUT_SECONDS = 240.0
