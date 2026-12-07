"""Additional classifier signal coverage (risk, LOC, message extract)."""

from __future__ import annotations

from devflow_factory.router import (
    ClassificationSignals,
    RulesTaskClassifier,
    extract_text_from_messages,
)


def test_high_risk_elevates_to_large() -> None:
    clf = RulesTaskClassifier()
    tier = clf.classify(
        ClassificationSignals(text="update a helper function", risk="high")
    )
    assert tier == "large"


def test_loc_hint_elevates_tier() -> None:
    clf = RulesTaskClassifier()
    medium = clf.classify(
        ClassificationSignals(text="touch helpers", loc_hint=100, risk="low")
    )
    large = clf.classify(
        ClassificationSignals(text="touch helpers", loc_hint=500, risk="low")
    )
    assert medium == "medium"
    assert large == "large"


def test_extract_text_from_messages() -> None:
    class Msg:
        def __init__(self, content: object) -> None:
            self.content = content

    text = extract_text_from_messages(
        [
            Msg("hello"),
            {"content": [{"type": "text", "text": "world"}]},
            Msg([{"type": "text", "text": "again"}]),
        ]
    )
    assert "hello" in text
    assert "world" in text
    assert "again" in text
