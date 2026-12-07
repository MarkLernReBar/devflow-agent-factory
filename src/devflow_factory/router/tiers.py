"""Model tier vocabulary shared by classifier and policy."""

from __future__ import annotations

from typing import Literal, cast

TierName = Literal["nano", "small", "medium", "large"]

TIERS: tuple[TierName, ...] = ("nano", "small", "medium", "large")

TIER_RANK: dict[TierName, int] = {
    "nano": 0,
    "small": 1,
    "medium": 2,
    "large": 3,
}


def coerce_tier(value: str) -> TierName:
    normalized = value.strip().lower()
    if normalized not in TIER_RANK:
        raise ValueError(f"Unknown tier {value!r}; expected one of {TIERS}")
    return cast(TierName, normalized)


def max_tier(a: TierName, b: TierName) -> TierName:
    return a if TIER_RANK[a] >= TIER_RANK[b] else b
