from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Iterable


@dataclass(frozen=True)
class CosmeticRule:
    canonical_name: str
    aliases: tuple[str, ...]
    penalty: int
    tier: str  # "HIGH_CONCERN", "MODERATE_CONCERN", "FRAGRANCE_ALLERGEN", "DRYING_ALCOHOL"
    reason: str


@dataclass
class CosmeticScoreResult:
    health_score: int
    rating_band: str
    flagged_ingredients: list[dict[str, object]] = field(default_factory=list)
    positive_signals: list[str] = field(default_factory=list)
    breakdown: dict[str, object] = field(default_factory=dict)


DEFAULT_RULES: tuple[CosmeticRule, ...] = (
    CosmeticRule(
        canonical_name="formaldehyde donors / releasers",
        aliases=("dmdm hydantoin", "imidazolidinyl urea", "diazolidinyl urea", "quaternium-15", "bronopol"),
        penalty=25,
        tier="HIGH_CONCERN",
        reason="Can release formaldehyde over shelf life; potential sensitizer/irritant.",
    ),
    CosmeticRule(
        canonical_name="oxybenzone / bp-3",
        aliases=("oxybenzone", "benzophenone-3"),
        penalty=20,
        tier="HIGH_CONCERN",
        reason="High skin absorption/endocrine screening concern and reef/environmental flag.",
    ),
    CosmeticRule(
        canonical_name="hydroquinone",
        aliases=("hydroquinone",),
        penalty=30,
        tier="HIGH_CONCERN",
        reason="Restricted depigmenting agent; risk of irritation and exogenous ochronosis.",
    ),
    CosmeticRule(
        canonical_name="parabens",
        aliases=("methylparaben", "ethylparaben", "propylparaben", "butylparaben", "isobutylparaben"),
        penalty=12,
        tier="MODERATE_CONCERN",
        reason="Preservative class with endocrine-activity screening discussions.",
    ),
    CosmeticRule(
        canonical_name="peg / ethoxylated surfactants",
        aliases=("peg-", "ppg-", "ceteareth-", "oleth-", "laureth-"),
        penalty=10,
        tier="MODERATE_CONCERN",
        reason="Ethoxylated ingredient; may carry trace 1,4-dioxane or ethylene oxide impurities.",
    ),
    CosmeticRule(
        canonical_name="strong sulfates",
        aliases=("sodium lauryl sulfate", "ammonium lauryl sulfate"),
        penalty=12,
        tier="MODERATE_CONCERN",
        reason="Strong anionic surfactant that can strip skin barrier lipids.",
    ),
    CosmeticRule(
        canonical_name="drying alcohols",
        aliases=("alcohol denat", "denatured alcohol", "isopropyl alcohol", "sd alcohol"),
        penalty=8,
        tier="DRYING_ALCOHOL",
        reason="Volatile alcohol that can dry or irritate sensitive skin at higher concentrations.",
    ),
    CosmeticRule(
        canonical_name="fragrance / common allergens",
        aliases=(
            "parfum",
            "fragrance",
            "linalool",
            "limonene",
            "citral",
            "geraniol",
            "citronellol",
            "eugenol",
            "coumarin",
        ),
        penalty=6,
        tier="FRAGRANCE_ALLERGEN",
        reason="Fragrance component or EU-listed contact allergen for sensitive skin.",
    ),
)

BENEFICIAL_MARKERS: tuple[tuple[str, str], ...] = (
    ("niacinamide", "Niacinamide (barrier support)"),
    ("ceramide", "Ceramides (lipid barrier support)"),
    ("hyaluronic acid", "Hyaluronic acid / humectant"),
    ("sodium hyaluronate", "Sodium hyaluronate (hydration)"),
    ("panthenol", "Panthenol / Pro-Vitamin B5"),
    ("glycerin", "Glycerin (humectant)"),
    ("centella asiatica", "Centella asiatica (soothing)"),
    ("squalane", "Squalane (emollient)"),
)


def _normalize_token(text: str) -> str:
    cleaned = re.sub(r"\([^)]*\)", " ", text.lower())
    cleaned = re.sub(r"[^a-z0-9\s\-/]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def rating_band_from_score(score: int) -> str:
    if score >= 75:
        return "EXCELLENT"
    if score >= 55:
        return "GOOD"
    if score >= 35:
        return "POOR"
    return "BAD"


def score_cosmetic_ingredients(
    ingredients: Iterable[str],
    rules: Iterable[CosmeticRule] = DEFAULT_RULES,
) -> CosmeticScoreResult:
    normalized_items = [_normalize_token(item) for item in ingredients if _normalize_token(item)]
    joined = " | ".join(normalized_items)

    score = 85
    flagged: list[dict[str, object]] = []
    seen_rules: set[str] = set()

    for idx, item in enumerate(normalized_items):
        position_weight = 1.2 if idx < 5 else 1.0
        for rule in rules:
            if any(alias in item for alias in rule.aliases):
                applied_penalty = int(round(rule.penalty * position_weight))
                score -= applied_penalty
                if rule.canonical_name not in seen_rules:
                    seen_rules.add(rule.canonical_name)
                    flagged.append(
                        {
                            "ingredient": item,
                            "group": rule.canonical_name,
                            "tier": rule.tier,
                            "penalty": applied_penalty,
                            "reason": rule.reason,
                        }
                    )

    positives: list[str] = []
    for marker, label in BENEFICIAL_MARKERS:
        if marker in joined:
            positives.append(label)
            score += 3

    score = max(0, min(100, score))
    band = rating_band_from_score(score)

    breakdown: dict[str, object] = {
        "base_score": 85,
        "ingredient_count": len(normalized_items),
        "flagged_count": len(flagged),
        "positive_count": len(positives),
        "flagged_ingredients": flagged,
        "positive_signals": positives,
    }

    return CosmeticScoreResult(
        health_score=score,
        rating_band=band,
        flagged_ingredients=flagged,
        positive_signals=positives,
        breakdown=breakdown,
    )