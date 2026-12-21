import json
from functools import lru_cache
from typing import Annotated, List, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Not a setting: a stale APP_VERSION in .env must not misreport the running code.
APP_VERSION = "0.1.0"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra="ignore"
    )

    app_name: str = "Sports & Internet Jobs"
    environment: str = "development"
    database_url: str = "postgresql+psycopg2://sijobs:sijobs@postgres:5432/sijobs"
    rss_base_url: str = "http://localhost:8000"

    scheduler_enabled: bool = True
    scheduler_digest_hour_utc: int = 1
    scheduler_digest_minute_utc: int = 0

    official_sources_enabled: bool = True
    # Comma-separated source ids (see GET /sources/official). ENABLED_SOURCES,
    # when set, is an allow-list; DISABLED_SOURCES always wins.
    enabled_sources: str = ""
    disabled_sources: str = "anta_stores,fila_stores"
    official_source_interval_minutes: int = 360
    official_source_stagger_seconds: int = 20
    official_source_timeout_seconds: int = 30
    official_source_max_jobs_per_source: int = 5000
    job_board_max_jobs_per_source: int = 20000
    job_board_run_budget_seconds: int = 2400
    official_source_max_pages_per_source: int = 100
    official_source_stale_after_days: int = 21
    official_source_verify_tls: bool = True
    # Optional logged-in cookies for job boards that block anonymous search.
    liepin_cookie: Optional[str] = None
    zhaopin_cookie: Optional[str] = None
    job51_cookie: Optional[str] = None
    boss_cookie: Optional[str] = None

    llm_rerank_enabled: bool = False
    llm_provider: str = "openai"
    llm_api_key: Optional[str] = None
    llm_base_url: Optional[str] = None
    llm_api_version: Optional[str] = None
    llm_azure_use_default_credential: bool = False
    llm_azure_scope: str = "https://ai.azure.com/.default"
    llm_model: str = "gpt-4o-mini"
    llm_temperature: Optional[float] = None
    llm_timeout_seconds: int = 30
    llm_verify_tls: bool = True
    llm_request_max_retries: int = 2
    llm_request_retry_backoff_seconds: float = 1.5
    llm_abort_after_consecutive_failures: int = 8
    llm_rerank_interval_minutes: int = 30
    llm_max_jobs_per_run: int = 60
    llm_commit_every_jobs: int = 20
    llm_min_rule_score: float = 40
    llm_only_unscored: bool = True
    llm_reject_early_career: bool = True
    llm_target_profile: str = (
        "Director / head-level (or senior manager) roles in mainland China, Shanghai first, "
        "then Jiangsu/Zhejiang. Candidate: 18 years across sports brands (adidas product ops "
        "and supply chain, The North Face supply chain and business ops, Nike dealer business "
        "planning and DTC/wholesale analytics) and top Chinese internet platforms (Ant Group "
        "client expansion and platform ops P7, Pinduoduo merchant recruitment, Dewu director "
        "of merchant recruitment and brand ops D8, JD footwear buying P8, Vipshop head of "
        "business V7 for Nike and adidas, sports footwear category). Fits: merchant "
        "recruitment and operations (招商/商家运营), category management and buying "
        "(品类/采销/买手), brand partnerships and BD, e-commerce operations, channel and "
        "dealer management, merchandising and business planning, supply chain, strategy and "
        "data analysis, at sports, outdoor and apparel brands, sports retail, sports "
        "internet, e-commerce and internet platforms, and fintech/payment platforms. "
        "Engineering, design, store-level retail and junior roles are not a fit."
    )

    high_match_threshold: int = 70
    allowed_origins: Annotated[List[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]
    )

    job_max_age_days: int = 0
    job_max_age_undated_days: int = 0

    digest_email_enabled: bool = False
    digest_email_smtp_host: Optional[str] = None
    digest_email_smtp_port: int = 587
    digest_email_smtp_username: Optional[str] = None
    digest_email_smtp_password: Optional[str] = None
    digest_email_sender: Optional[str] = None
    digest_email_recipients: str = ""
    digest_email_use_tls: bool = True

    @field_validator("llm_temperature", mode="before")
    @classmethod
    def blank_temperature_means_unset(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("llm_target_profile", mode="before")
    @classmethod
    def blank_profile_means_default(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return cls.model_fields["llm_target_profile"].default
        return value

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_allowed_origins(cls, value: object) -> object:
        if isinstance(value, list):
            return value
        if not isinstance(value, str):
            return value
        text = value.strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                pass
            else:
                if isinstance(parsed, list):
                    return [str(item).strip() for item in parsed if str(item).strip()]
        return [item.strip() for item in text.split(",") if item.strip()]

    def csv_items(self, value: str) -> List[str]:
        return [item.strip() for item in value.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
