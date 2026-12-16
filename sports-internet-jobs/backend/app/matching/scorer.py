"""Rule-based relevance score (0-100) from the candidate profile. It ranks jobs
until LLM fit scoring is switched on; the LLM reranker uses it as a gate."""

from typing import Optional

from app.official.location import LocationCategory, classify_official_location
from app.official.registry import SPORTS_CATEGORIES
from app.profile import get_profile, matches_any

LOCATION_POINTS = {
    LocationCategory.CONFIRMED_SHANGHAI: 15,
    LocationCategory.CONFIRMED_YANGTZE_DELTA: 10,
    LocationCategory.CONFIRMED_MAINLAND: 3,
    LocationCategory.UNCLASSIFIED: 3,
}


def score_job(
    title: str, description: str, location: str, category: Optional[str] = None
) -> float:
    profile = get_profile()
    title = title or ""
    blob = f"{title} {description or ''}"
    if matches_any(title, profile.negative):
        return 0

    score = 0.0
    if matches_any(title, profile.core_roles):
        score += 40
    elif matches_any(title, profile.adjacent_roles):
        score += 20
    elif matches_any(description, profile.core_roles):
        score += 10

    if matches_any(title, profile.top_seniority):
        score += 25
    elif matches_any(title, profile.senior_seniority):
        score += 15

    if category in SPORTS_CATEGORIES or matches_any(blob, profile.industry):
        score += 10

    score += LOCATION_POINTS.get(classify_official_location(location), 0)

    if matches_any(title, profile.off_profile) and not matches_any(title, profile.core_roles):
        score = min(score, 15)
    return max(0.0, min(score, 100.0))
