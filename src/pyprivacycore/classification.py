"""Personal-data classification.

Categories describe *what kind* of personal data a field holds. They drive
the rest of the package: special categories (GDPR Art. 9) need an Art. 9
condition, direct identifiers are what pseudonymization removes, and
retention rules are written per category.

``classify_field`` is deterministic and evidence-based: it matches field
names against known patterns and says which pattern matched. It never
asserts a category without evidence, and a name it does not recognise is
``unclassified`` (review it), not "not personal data".
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# category -> (description, is_special_category, is_direct_identifier)
CATEGORIES: dict[str, tuple[str, bool, bool]] = {
    "direct_identifier": ("Identifies a person on its own (email, phone, name, government id)", False, True),
    "online_identifier": ("Device, cookie, advertising or customer id", False, False),
    "contact": ("Postal address and other contact details", False, True),
    "demographic": ("Age, gender, date of birth", False, False),
    "location": ("Precise or coarse location, IP address", False, False),
    "behavioural": ("Browsing, events, clicks, engagement", False, False),
    "transactional": ("Orders, payments, purchase history, value", False, False),
    "financial": ("Bank, card or credit details", False, False),
    "communications": ("Message content, call notes, transcripts", False, False),
    "voice": ("Voice recordings", False, False),
    "inferred": ("Scores, segments, predictions about a person", False, False),
    "consent": ("Consent and preference records", False, False),
    "health": ("Health data (Art. 9)", True, False),
    "biometric": ("Biometric data used for identification (Art. 9)", True, False),
    "special_other": ("Racial or ethnic origin, political opinions, religion, union membership, sex life or orientation, genetic data (Art. 9)", True, False),
    "criminal": ("Criminal convictions and offences (Art. 10)", True, False),
    "children": ("Data about children", False, False),
}

SPECIAL_CATEGORIES = frozenset(k for k, v in CATEGORIES.items() if v[1])
DIRECT_IDENTIFIERS = frozenset(k for k, v in CATEGORIES.items() if v[2])

_PATTERNS: tuple[tuple[str, str], ...] = (
    ("health", r"(health|diagnos|medical|medication|allerg|disab|pregnan|bmi)"),
    ("biometric", r"(biometric|fingerprint|face_?(id|print|template)|voiceprint|iris)"),
    ("special_other", r"(ethnic|race|religio|political|union_member|sexual|orientation|genetic)"),
    ("criminal", r"(criminal|conviction|offen[cs]e)"),
    ("financial", r"(iban|card_?(number|no)|pan_number|account_?number|routing|credit_?score|bank)"),
    ("direct_identifier", r"(^|_)(e_?mail|phone|mobile|msisdn|first_?name|last_?name|full_?name|surname|passport|ssn|aadhaar|national_?id|tax_?id)($|_)"),
    ("location", r"(^|_)(ip|ip_?address|lat|latitude|lon|lng|longitude|geo|city|region|country)($|_)"),
    ("contact", r"(address|street|postcode|postal|zip_?code)"),
    ("demographic", r"(^|_)(age|gender|dob|date_?of_?birth|birth_?date)($|_)"),
    ("children", r"(child|minor|kid|parental)"),
    ("voice", r"(recording|audio_?url|voice_?file)"),
    ("communications", r"(transcript|message_?body|note|call_?summary|chat)"),
    ("consent", r"(consent|opt_?in|opt_?out|preference)"),
    ("inferred", r"(score|segment|propensity|churn|ltv|lifetime_?value|cluster|prediction)"),
    ("transactional", r"(order|purchase|transaction|payment|revenue|amount|basket|cart)"),
    ("online_identifier", r"(^|_)(user_?id|customer_?id|client_?id|device_?id|cookie|anonymous_?id|distinct_?id|subject_?id|gclid|fbclid|idfa|gaid|session_?id)($|_)"),
    ("behavioural", r"(event|click|page_?view|session|visit|referrer|utm_)"),
)
_COMPILED = tuple((cat, re.compile(rx)) for cat, rx in _PATTERNS)


def _normalise(name: str) -> str:
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


@dataclass(frozen=True)
class Classification:
    field: str
    category: str  # a key of CATEGORIES, or "unclassified"
    evidence: str
    special: bool
    direct_identifier: bool

    def to_dict(self) -> dict:
        return {
            "field": self.field,
            "category": self.category,
            "evidence": self.evidence,
            "special": self.special,
            "direct_identifier": self.direct_identifier,
        }


def classify_field(name: str) -> Classification:
    norm = _normalise(name)
    for category, rx in _COMPILED:
        match = rx.search(norm)
        if match:
            _, special, direct = CATEGORIES[category]
            return Classification(name, category, f"name matched '{match.group(0).strip('_')}'", special, direct)
    return Classification(name, "unclassified", "no pattern matched; review", False, False)


def classify_fields(names) -> list[Classification]:
    return [classify_field(n) for n in names]
