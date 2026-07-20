import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


DEFAULT_OPENAI_MODEL = "gpt-5.6"


@dataclass(frozen=True)
class Settings:
    openai_api_key: str | None = field(default=None, repr=False)
    openai_model: str = DEFAULT_OPENAI_MODEL
    openai_agent_model: str | None = None
    frontend_origins: tuple[str, ...] = (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    )
    ai_request_timeout_seconds: float = 30.0
    mcp_request_timeout_seconds: float = 10.0
    environment: str = "development"
    database_path: Path = field(default_factory=lambda: Path(__file__).resolve().parents[2] / "carerelay.db")

    @property
    def has_openai_api_key(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def agent_model(self) -> str:
        return self.openai_agent_model or self.openai_model


def load_settings() -> Settings:
    root_env = Path(__file__).resolve().parents[2] / ".env"
    load_dotenv(root_env, override=False)

    timeout = _float_from_env("AI_REQUEST_TIMEOUT_SECONDS", default=30.0)
    mcp_timeout = _float_from_env("MCP_REQUEST_TIMEOUT_SECONDS", default=10.0)

    environment = os.getenv("CARE_RELAY_ENV", "development").lower()
    configured_origins = os.getenv("FRONTEND_ORIGINS")
    frontend_origins = _parse_origins(configured_origins) if configured_origins is not None else (
        ("http://localhost:5173", "http://127.0.0.1:5173") if environment == "development" else ()
    )

    return Settings(
        openai_api_key=os.getenv("OPENAI_API_KEY") or None,
        openai_model=os.getenv("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL,
        openai_agent_model=os.getenv("OPENAI_AGENT_MODEL") or None,
        ai_request_timeout_seconds=timeout,
        mcp_request_timeout_seconds=mcp_timeout,
        frontend_origins=frontend_origins,
        environment=environment,
        database_path=Path(os.getenv("CARE_RELAY_DATABASE_PATH", str(Path(__file__).resolve().parents[2] / "carerelay.db"))),
    )


def _parse_origins(value: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()))


def _float_from_env(name: str, default: float) -> float:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    try:
        return float(raw_value)
    except ValueError:
        return default
