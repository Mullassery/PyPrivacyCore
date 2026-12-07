"""Privacy building blocks: classification, legal basis, retention,
processing registry and incident records.

Not legal advice. These tools document and check declarations; they do not
decide whether processing is lawful.
"""

__version__ = "0.1.1"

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

__all__ = [
    "ART9_CONDITIONS",
    "CATEGORIES",
    "DIRECT_IDENTIFIERS",
    "DPIA_CRITERIA",
    "LEGAL_BASES",
    "SPECIAL_CATEGORIES",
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
    "__version__",
    "add_period",
    "check_legal_basis",
    "classify_field",
    "classify_fields",
    "parse_period",
]
