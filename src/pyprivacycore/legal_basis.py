"""Legal basis declarations (GDPR Art. 6, Art. 9).

This module checks that a declaration is *complete*: that it names one of
the six Art. 6 bases, that the bases which need a documented assessment
reference one, and that special-category processing names an Art. 9
condition. It cannot decide whether a basis is *appropriate*; that is a
judgment for the controller.

Legal basis is separate from consent: consent is one of six bases, and a
``consent`` declaration says only that the processing must also pass a
consent check at run time (see pyconsent).
"""

from __future__ import annotations

from dataclasses import dataclass

LEGAL_BASES: dict[str, str] = {
    "consent": "Art. 6(1)(a) consent",
    "contract": "Art. 6(1)(b) performance of a contract",
    "legal_obligation": "Art. 6(1)(c) legal obligation",
    "vital_interests": "Art. 6(1)(d) vital interests",
    "public_task": "Art. 6(1)(e) public task",
    "legitimate_interests": "Art. 6(1)(f) legitimate interests",
}

# Bases that should be backed by a documented assessment.
ASSESSMENT_REQUIRED = {
    "legitimate_interests": "a legitimate interests assessment (LIA)",
    "legal_obligation": "the law that imposes the obligation",
    "public_task": "the law that sets out the task",
}

ART9_CONDITIONS: dict[str, str] = {
    "explicit_consent": "Art. 9(2)(a)",
    "employment_social_security": "Art. 9(2)(b)",
    "vital_interests": "Art. 9(2)(c)",
    "not_for_profit": "Art. 9(2)(d)",
    "made_public": "Art. 9(2)(e)",
    "legal_claims": "Art. 9(2)(f)",
    "substantial_public_interest": "Art. 9(2)(g)",
    "health_care": "Art. 9(2)(h)",
    "public_health": "Art. 9(2)(i)",
    "archiving_research": "Art. 9(2)(j)",
}


@dataclass(frozen=True)
class LegalBasis:
    type: str
    assessment_reference: str | None = None
    art9_condition: str | None = None

    @classmethod
    def from_dict(cls, data) -> LegalBasis:
        if isinstance(data, str):
            return cls(type=data)
        if not isinstance(data, dict):
            raise TypeError("legal_basis must be a string or an object")
        return cls(
            type=str(data.get("type", "")),
            assessment_reference=data.get("assessment_reference"),
            art9_condition=data.get("art9_condition"),
        )

    def to_dict(self) -> dict:
        out: dict = {"type": self.type}
        if self.assessment_reference:
            out["assessment_reference"] = self.assessment_reference
        if self.art9_condition:
            out["art9_condition"] = self.art9_condition
        return out

    @property
    def requires_consent_check(self) -> bool:
        return self.type == "consent" or self.art9_condition == "explicit_consent"


def check_legal_basis(basis: LegalBasis, *, special_category: bool) -> list[tuple[str, str, str]]:
    """Return (severity, rule, message) findings. Empty means complete."""
    findings: list[tuple[str, str, str]] = []
    if basis.type not in LEGAL_BASES:
        findings.append(("error", "legal_basis.unknown", f"unknown legal basis {basis.type!r}; use one of {sorted(LEGAL_BASES)}"))
        return findings
    need = ASSESSMENT_REQUIRED.get(basis.type)
    if need and not basis.assessment_reference:
        findings.append(("error", "legal_basis.assessment_missing", f"{basis.type} needs assessment_reference pointing to {need}"))
    if special_category:
        if not basis.art9_condition:
            findings.append(("error", "legal_basis.art9_missing", "special-category data needs an Art. 9 condition (art9_condition)"))
        elif basis.art9_condition not in ART9_CONDITIONS:
            findings.append(("error", "legal_basis.art9_unknown", f"unknown Art. 9 condition {basis.art9_condition!r}"))
    elif basis.art9_condition and basis.art9_condition not in ART9_CONDITIONS:
        findings.append(("error", "legal_basis.art9_unknown", f"unknown Art. 9 condition {basis.art9_condition!r}"))
    return findings
