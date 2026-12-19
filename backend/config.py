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

    # Inference (real models served by the inference gateway)
    llm_base_url: str = "http://localhost:8002"
    default_model: str = "slm-qwen3-base:q4_k_m"

    # Database
    database_url: str = "sqlite:///./devslm.db"

    # Auth
    jwt_secret: str = "dev-only-change-me"
    jwt_expire_minutes: int = 1440
    admin_email: str = "admin@devslm.local"
    admin_password: str = "change-me"

    # GitHub (a real token is required in production)
    github_token: str = ""
    github_webhook_secret: str = ""

    # Deployment environment health URLs (empty -> "unknown", never faked)
    deploy_staging_url: str = ""
    deploy_canary_url: str = ""
    deploy_production_url: str = ""

    # Security safeguard defaults (mirrored into the Setting table on startup)
    input_validation: bool = True
    output_filter: bool = True
    sandbox_execution: bool = True
    tool_allowlist: bool = True
    human_in_loop: bool = True
    audit_logging: bool = True

    # Sandbox
    sandbox_image: str = "devslm-sandbox:latest"

    # Agent autonomy budgets (enforced per workflow run; see agents/budget.py).
    # A run that exceeds any limit is stopped cleanly and flagged, never silently.
    autonomy_max_steps: int = 24
    autonomy_max_tokens: int = 40000
    autonomy_max_cost_usd: float = 0.5
    autonomy_max_seconds: float = 900.0
    workflow_max_fix_iterations: int = 2

    # Context/token budget: the PR diff carried into a workflow node is compressed
    # to this many (estimated) tokens; the saving is measured, not assumed.
    # See agents/context.py.
    workflow_context_budget_tokens: int = 6000

    # Benchmark datasets (slm-benchmark-private package: test/ inputs +
    # private/test/ references). Empty -> fall back to /benchmark-data
    # (compose mount) and then the default host archive path.
    benchmark_data_dir: str = ""

    @property
    def github_configured(self) -> bool:
        return bool(self.github_token)


settings = Settings()
