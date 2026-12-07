from pyprivacycore import classify_field


def test_direct_identifiers_and_evidence():
    c = classify_field("customerEmail")
    assert c.category == "direct_identifier" and c.direct_identifier
    assert "e_mail" in c.evidence or "email" in c.evidence


def test_special_category_wins_over_generic():
    assert classify_field("health_score").category == "health"
    assert classify_field("health_score").special


def test_ids_and_behaviour():
    assert classify_field("anonymous_id").category == "online_identifier"
    assert classify_field("page_view_count").category == "behavioural"
    assert classify_field("ip_address").category == "location"
    assert classify_field("churn_propensity").category == "inferred"


def test_unknown_is_unclassified_not_safe():
    c = classify_field("zzz")
    assert c.category == "unclassified"
    assert "review" in c.evidence
