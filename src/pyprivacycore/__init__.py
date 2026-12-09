"""Privacy building blocks: classification, legal basis, retention,
processing registry and incident records.

Not legal advice. These tools document and check declarations; they do not
decide whether processing is lawful.
"""

__version__ = "0.3.1"

from .classification import (
    CATEGORIES,
    DIRECT_IDENTIFIERS,
    SPECIAL_CATEGORIES,
    Classification,
    classify_field,
    classify_fields,
)
from .errors import PrivacyError, RegistryError
from .incident import Incident
from .legal_basis import ART9_CONDITIONS, LEGAL_BASES, LegalBasis, check_legal_basis
from .registry import DPIA_CRITERIA, TRANSFER_MECHANISMS, Finding, ProcessingActivity, Registry
from .retention import (
    RetentionAction,
    RetentionDecision,
    RetentionPolicy,
    RetentionRule,
    add_period,
    parse_period,
)
from .retention_plan import (
    PLAN_SCHEMA,
    TARGETS_SCHEMA,
    RetentionTarget,
    RetentionTargets,
    build_plan,
    find_targets,
    load_policies,
    subtract_period,
)

__all__ = [
    "ART9_CONDITIONS",
    "CATEGORIES",
    "DIRECT_IDENTIFIERS",
    "DPIA_CRITERIA",
    "LEGAL_BASES",
    "PLAN_SCHEMA",
    "SPECIAL_CATEGORIES",
    "TARGETS_SCHEMA",
    "TRANSFER_MECHANISMS",
    "Classification",
    "Finding",
    "Incident",
    "LegalBasis",
    "PrivacyError",
    "ProcessingActivity",
    "Registry",
    "RegistryError",
    "RetentionAction",
    "RetentionDecision",
    "RetentionPolicy",
    "RetentionRule",
    "RetentionTarget",
    "RetentionTargets",
    "__version__",
    "add_period",
    "build_plan",
    "check_legal_basis",
    "classify_field",
    "classify_fields",
    "find_targets",
    "load_policies",
    "parse_period",
    "subtract_period",
]
