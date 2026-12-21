from sqlalchemy import case, desc, func

from app.models.job import Job

JOB_SORTS = ("relevance", "newest", "ai_score")

LOCATION_RANK = case(
    (Job.location_category == "confirmed_shanghai", 0),
    (Job.location_category == "confirmed_yangtze_delta", 1),
    (Job.location_category == "confirmed_mainland", 2),
    else_=3,
)


def job_date():
    """When a job was posted, or first collected if its source gives no date."""
    return func.coalesce(Job.posted_at, Job.first_seen_at)


def newest_first():
    # Postgres puts NULLs first in a descending sort; a row without either date goes last.
    return (desc(job_date()).nulls_last(), desc(Job.id))


def job_order(sort: str):
    if sort == "ai_score":
        # Equal AI scores are common (the model favours round numbers), so they go
        # newest first. Unscored jobs follow every scored one, best rule score first.
        unscored_rule_score = case((Job.llm_fit_score.is_(None), Job.match_score))
        return (
            desc(Job.llm_fit_score).nulls_last(),
            desc(unscored_rule_score).nulls_last(),
            *newest_first(),
        )
    if sort == "relevance":
        # Shanghai first, then Jiangsu/Zhejiang, then the rest of the mainland;
        # within each, the profile rule score, then newest.
        return (LOCATION_RANK, desc(Job.match_score), *newest_first())
    return newest_first()
