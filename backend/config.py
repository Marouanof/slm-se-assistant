"""Runtime settings for the DevSLM backend.

Values come from the environment (see .env.example). The defaults are chosen so
the backend also runs standalone (`uvicorn main:app`) without docker.
"""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Inference
    llm_base_url: str = "http://localhost:8001"

    # Database
    database_url: str = "sqlite:///./devslm.db"

    # Auth
    jwt_secret: str = "dev-only-change-me"
    jwt_expire_minutes: int = 1440

    # GitHub
    github_token: str = "mock"

    # Security safeguard defaults (mirrored into the Setting table on startup)
    input_validation: bool = True
    output_filter: bool = True
    sandbox_execution: bool = True
    tool_allowlist: bool = True
    human_in_loop: bool = True
    audit_logging: bool = True

    models_dir: str = str(REPO_ROOT / "models")

    # Sandbox
    sandbox_image: str = "devslm-sandbox:latest"

    @property
    def github_mock(self) -> bool:
        return self.github_token.lower() in ("", "mock")


settings = Settings()
