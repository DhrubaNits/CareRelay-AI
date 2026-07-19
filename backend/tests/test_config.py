from app.config import Settings, load_settings


def test_settings_do_not_expose_secret_in_repr() -> None:
    settings = Settings(openai_api_key="secret-value")

    assert "secret-value" not in repr(settings)


def test_settings_load_missing_key_as_not_configured(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)

    settings = load_settings()

    assert settings.openai_api_key is None
    assert settings.has_openai_api_key is False
    assert settings.openai_model == "gpt-5.6"
