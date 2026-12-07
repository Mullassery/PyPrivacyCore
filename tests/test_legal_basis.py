from pyprivacycore import LegalBasis, check_legal_basis


def rules(basis, special=False):
    return [r for _, r, _ in check_legal_basis(basis, special_category=special)]


def test_complete_bases():
    assert rules(LegalBasis("contract")) == []
    assert rules(LegalBasis("legitimate_interests", "LIA-1")) == []


def test_assessment_and_unknown():
    assert rules(LegalBasis("legitimate_interests")) == ["legal_basis.assessment_missing"]
    assert rules(LegalBasis("because")) == ["legal_basis.unknown"]


def test_special_category_needs_art9():
    assert rules(LegalBasis("consent"), special=True) == ["legal_basis.art9_missing"]
    assert rules(LegalBasis("consent", art9_condition="explicit_consent"), special=True) == []
    assert rules(LegalBasis("consent", art9_condition="vibes"), special=True) == ["legal_basis.art9_unknown"]


def test_consent_check_flag():
    assert LegalBasis("consent").requires_consent_check
    assert LegalBasis("contract", art9_condition="explicit_consent").requires_consent_check
    assert not LegalBasis("contract").requires_consent_check
