"""The candidate profile (config/profile.yaml): search keywords for collectors and
keyword tiers for the rule score."""

import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Iterable, List, Sequence

import yaml

DEFAULT_PROFILE_PATH = Path(__file__).resolve().parents[1] / "config" / "profile.yaml"


@dataclass(frozen=True)
class Profile:
    name: str = "default"
    search_keywords: Sequence[str] = ()
    job_board_keywords: Sequence[str] = ()
    job_board_cities: Sequence[str] = ()
    core_roles: Sequence[str] = ()
    adjacent_roles: Sequence[str] = ()
    top_seniority: Sequence[str] = ()
    senior_seniority: Sequence[str] = ()
    industry: Sequence[str] = ()
    negative: Sequence[str] = ()
    off_profile: Sequence[str] = ()
    _patterns: dict = field(default_factory=dict, compare=False, repr=False)


def _strings(value) -> List[str]:
    return [str(item).strip() for item in (value or []) if str(item).strip()]


def profile_path() -> Path:
    return Path(os.environ.get("PROFILE_PATH") or DEFAULT_PROFILE_PATH)


@lru_cache
def get_profile() -> Profile:
    path = profile_path()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    data = data or {}
    roles = data.get("role_keywords") or {}
    seniority = data.get("seniority_keywords") or {}
    return Profile(
        name=str(data.get("profile_name") or "default"),
        search_keywords=_strings(data.get("search_keywords")),
        job_board_keywords=_strings(data.get("job_board_keywords")),
        job_board_cities=_strings(data.get("job_board_cities")),
        core_roles=_strings(roles.get("core")),
        adjacent_roles=_strings(roles.get("adjacent")),
        top_seniority=_strings(seniority.get("top")),
        senior_seniority=_strings(seniority.get("senior")),
        industry=_strings(data.get("industry_keywords")),
        negative=_strings(data.get("negative_keywords")),
        off_profile=_strings(data.get("off_profile_keywords")),
    )


def search_keywords() -> List[str]:
    return list(get_profile().search_keywords)


_ASCII = re.compile(r"^[\x00-\x7f]+$")


@lru_cache(maxsize=4096)
def _keyword_pattern(keyword: str) -> re.Pattern:
    lowered = keyword.lower()
    escaped = re.escape(lowered)
    if not _ASCII.match(lowered):
        return re.compile(escaped)
    # ASCII words must start at a word boundary ("ka" must not match "kafka");
    # short ones must also end at one ("gm", "bd", "hr").
    tail = r"(?![a-z])" if len(lowered) <= 3 else ""
    return re.compile(rf"(?<![a-z]){escaped}{tail}")


def matches_any(text: str, keywords: Iterable[str]) -> bool:
    lowered = (text or "").lower()
    return any(_keyword_pattern(keyword).search(lowered) for keyword in keywords)


def is_relevant_title(title: str) -> bool:
    """A role worth keeping from a portal that is mostly unrelated jobs."""
    profile = get_profile()
    return matches_any(title, profile.core_roles) or (
        matches_any(title, profile.adjacent_roles) and not matches_any(title, profile.off_profile)
    )
