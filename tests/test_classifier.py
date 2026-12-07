"""Unit tests for rules-first task classification."""

from __future__ import annotations

from devflow_factory.router import ClassificationSignals, RulesTaskClassifier


def test_nano_status_prompt() -> None:
    clf = RulesTaskClassifier()
    assert clf.classify_text("status update please") == "nano"


def test_small_scoped_edit() -> None:
    clf = RulesTaskClassifier()
    assert clf.classify_text("Make a scoped edit to rename function foo") == "small"


def test_medium_multi_file_impl() -> None:
    clf = RulesTaskClassifier()
    assert (
        clf.classify_text("Implement the multi-file feature and PR review against AC")
        == "medium"
    )


def test_large_architecture() -> None:
    clf = RulesTaskClassifier()
    assert (
        clf.classify_text(
            "Design the architecture for a cross-surface migration with blast radius"
        )
        == "large"
    )


def test_file_count_elevates_tier() -> None:
    clf = RulesTaskClassifier()
    tier = clf.classify(
        ClassificationSignals(text="update helpers", file_count=6, risk="low")
    )
    assert tier == "large"


def test_hook_override() -> None:
    clf = RulesTaskClassifier(hook=lambda _text: "nano")
    assert clf.classify_text("architecture redesign across systems") == "nano"
