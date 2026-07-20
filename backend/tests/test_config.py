from pathlib import Path

from app.config import Settings, load_settings


def test_settings_do_not_expose_secret_in_repr() -> None:
    settings = Settings(openai_api_key="secret-value")

    assert "secret-value" not in repr(settings)


def test_settings_load_missing_key_as_not_configured(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_AGENT_MODEL", raising=False)

    settings = load_settings()

    assert settings.openai_api_key is None
    assert settings.has_openai_api_key is False
    assert settings.openai_model == "gpt-5.6"
    assert settings.agent_model == "gpt-5.6"


def test_agent_model_prefers_dedicated_configuration(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_MODEL", "existing-model")
    monkeypatch.setenv("OPENAI_AGENT_MODEL", "agent-model")
    assert load_settings().agent_model == "agent-model"


def test_database_path_comes_from_environment(monkeypatch, tmp_path: Path) -> None:
    database = tmp_path / "nested" / "carerelay.db"
    monkeypatch.setenv("CARE_RELAY_DATABASE_PATH", str(database))
    assert load_settings().database_path == database


def test_cors_origins_are_trimmed_and_deduplicated(monkeypatch) -> None:
    monkeypatch.setenv("FRONTEND_ORIGINS", " https://one.example/ ,https://two.example,https://one.example ")
    assert load_settings().frontend_origins == ("https://one.example", "https://two.example")


def test_production_has_no_implicit_localhost_origins(monkeypatch) -> None:
    monkeypatch.delenv("FRONTEND_ORIGINS", raising=False)
    monkeypatch.setenv("CARE_RELAY_ENV", "production")
    assert load_settings().frontend_origins == ()
