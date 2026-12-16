from app.core.config import APP_VERSION, Settings


def test_defaults_target_mainland_sports_and_internet_roles(monkeypatch):
    for name in (
        "OFFICIAL_SOURCES_ENABLED", "ENABLED_SOURCES", "DISABLED_SOURCES", "LLM_REJECT_EARLY_CAREER",
        "ALLOWED_ORIGINS", "LLM_TARGET_PROFILE", "LLM_MIN_RULE_SCORE", "LLM_RERANK_ENABLED",
        "OFFICIAL_SOURCE_STALE_AFTER_DAYS", "OFFICIAL_SOURCE_STAGGER_SECONDS", "LIEPIN_COOKIE",
    ):
        monkeypatch.delenv(name, raising=False)

    settings = Settings(_env_file=None)

    assert APP_VERSION == "0.1.0"
    assert settings.official_sources_enabled is True
    assert settings.enabled_sources == ""
    assert settings.disabled_sources == "anta_stores,fila_stores"
    assert settings.official_source_interval_minutes == 360
    assert settings.official_source_stagger_seconds == 20
    assert settings.official_source_stale_after_days == 21
    assert settings.liepin_cookie is None
    assert settings.llm_rerank_enabled is False
    assert settings.llm_min_rule_score == 40
    assert settings.llm_reject_early_career is True
    assert "Shanghai" in settings.llm_target_profile
    assert "Jiangsu/Zhejiang" in settings.llm_target_profile
    assert "Hong Kong" not in settings.llm_target_profile
    assert "http://localhost:3000" in settings.allowed_origins
    assert "http://127.0.0.1:3000" in settings.allowed_origins
    assert settings.job_max_age_days == 60
    assert settings.job_max_age_undated_days == 90
    assert settings.llm_request_max_retries == 2
    assert settings.llm_request_retry_backoff_seconds == 1.5
    assert settings.llm_abort_after_consecutive_failures == 8
    assert not hasattr(settings, "linkedin_allowed_locations")


def test_csv_items_trims_and_drops_blanks():
    assert Settings(_env_file=None).csv_items(" anta, ,nike ,") == ["anta", "nike"]


def test_blank_llm_temperature_is_treated_as_unset(monkeypatch):
    monkeypatch.setenv("LLM_TEMPERATURE", "")
    assert Settings(_env_file=None).llm_temperature is None

    monkeypatch.setenv("LLM_TEMPERATURE", "0.2")
    assert Settings(_env_file=None).llm_temperature == 0.2


def test_allowed_origins_accepts_csv_value(monkeypatch):
    monkeypatch.setenv(
        "ALLOWED_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    )
    settings = Settings(_env_file=None)
    assert settings.allowed_origins == [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]


def test_allowed_origins_accepts_json_array(monkeypatch):
    monkeypatch.setenv(
        "ALLOWED_ORIGINS",
        '["http://localhost:3000", "http://127.0.0.1:3000"]',
    )
    settings = Settings(_env_file=None)
    assert settings.allowed_origins == [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
