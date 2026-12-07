"""Production-path local model evaluation.

Sections:
- ``config``: effective configuration (local overrides honored), candidate
  selection/validation, allowlisted effective settings.
- ``metrics``: measurement definitions and extraction (never estimates).
- ``harness``: sequential evaluation using the real LocalClassifier /
  LocalSpecialistResponder runtime, with sanitized reporting.
- ``human_review``: authorized synthetic capture of ``review=human`` responses
  into the ignored ``evals/results/local/`` directory only.
"""

from .config import (
    EVALUATED_ROLES,
    ROLE_CONFIG_KEY,
    candidate_config,
    candidate_model_info,
    effective_config_source,
    effective_settings,
    load_effective_config,
    probe_candidate,
)
from .harness import (
    DEFAULT_CASES_PATH,
    DEFAULT_OUTPUT_PATH,
    CaseError,
    load_cases,
    run_evaluation,
)
from .human_review import (
    DEFAULT_REVIEW_PACKET,
    HUMAN_REVIEW_DIR,
    capture_human_review,
    select_human_review_cases,
)
from .metrics import METRIC_DEFINITIONS, extract_ollama_metrics

__all__ = [
    "DEFAULT_CASES_PATH",
    "DEFAULT_OUTPUT_PATH",
    "DEFAULT_REVIEW_PACKET",
    "EVALUATED_ROLES",
    "HUMAN_REVIEW_DIR",
    "METRIC_DEFINITIONS",
    "ROLE_CONFIG_KEY",
    "CaseError",
    "candidate_config",
    "candidate_model_info",
    "capture_human_review",
    "effective_config_source",
    "effective_settings",
    "extract_ollama_metrics",
    "load_cases",
    "load_effective_config",
    "probe_candidate",
    "run_evaluation",
    "select_human_review_cases",
]
