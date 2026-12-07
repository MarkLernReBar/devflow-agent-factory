"""Task classification to model tier (rules-first with optional hook override)."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from devflow_factory.router.tiers import TIERS, TierName, coerce_tier, max_tier

ClassifierHook = Callable[[str], TierName | None]

_NANO_PATTERNS = (
    r"\b(format|dedupe|deduplicate|status|summariz|classify|label|rename)\b",
    r"\b(typo|lint fix|trivial)\b",
)
_SMALL_PATTERNS = (
    r"\b(single[- ]file|scoped edit|checklist|todo list|small change)\b",
    r"\b(add a comment|rename function|update docs)\b",
)
_MEDIUM_PATTERNS = (
    r"\b(multi[- ]file|implement|implementation|pr review|acceptance)\b",
    r"\b(refactor|feature|integration)\b",
)
_LARGE_PATTERNS = (
    r"\b(architecture|cross[- ]surface|ambiguous|hard debug|root cause)\b",
    r"\b(system design|migrate|blast radius|production incident)\b",
)


@dataclass
class ClassificationSignals:
    """Lightweight signals consumed by the rules classifier."""

    text: str
    file_count: int | None = None
    loc_hint: int | None = None
    risk: str | None = None  # low | medium | high


@dataclass
class RulesTaskClassifier:
    """Rules-first task classifier with an optional callable override hook."""

    hook: ClassifierHook | None = None
    _compiled: dict[TierName, list[re.Pattern[str]]] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._compiled = {
            "nano": [re.compile(p, re.I) for p in _NANO_PATTERNS],
            "small": [re.compile(p, re.I) for p in _SMALL_PATTERNS],
            "medium": [re.compile(p, re.I) for p in _MEDIUM_PATTERNS],
            "large": [re.compile(p, re.I) for p in _LARGE_PATTERNS],
        }

    def classify_text(self, text: str) -> TierName:
        return self.classify(ClassificationSignals(text=text))

    def classify(self, signals: ClassificationSignals) -> TierName:
        text = signals.text or ""
        if self.hook is not None:
            override = self.hook(text)
            if override is not None:
                return coerce_tier(override)

        tier: TierName = "small" if len(text) < 280 else "medium"

        for candidate in TIERS:
            patterns = self._compiled[candidate]
            if any(p.search(text) for p in patterns):
                tier = max_tier(tier, candidate)

        if signals.file_count is not None:
            if signals.file_count >= 5:
                tier = max_tier(tier, "large")
            elif signals.file_count >= 2:
                tier = max_tier(tier, "medium")
            elif signals.file_count == 1:
                tier = max_tier(tier, "small")

        if signals.loc_hint is not None:
            if signals.loc_hint >= 400:
                tier = max_tier(tier, "large")
            elif signals.loc_hint >= 80:
                tier = max_tier(tier, "medium")

        if signals.risk:
            risk = signals.risk.lower()
            if risk in {"high", "gate", "prod"}:
                tier = max_tier(tier, "large")
            elif risk == "medium":
                tier = max_tier(tier, "medium")

        # Keep very short status-like prompts on nano unless elevated.
        if len(text.strip()) < 40 and not any(
            p.search(text) for p in self._compiled["large"] + self._compiled["medium"]
        ):
            if any(p.search(text) for p in self._compiled["nano"]):
                return "nano"

        return tier


def extract_text_from_messages(messages: list[object]) -> str:
    """Flatten recent message content for classification."""
    chunks: list[str] = []
    for message in messages[-6:]:
        content = getattr(message, "content", None)
        if content is None and isinstance(message, dict):
            content = message.get("content")
        if isinstance(content, str):
            chunks.append(content)
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, str):
                    chunks.append(part)
                elif isinstance(part, dict) and part.get("type") == "text":
                    chunks.append(str(part.get("text", "")))
    return "\n".join(chunks)
