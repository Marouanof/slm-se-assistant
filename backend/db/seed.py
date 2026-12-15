"""Idempotent startup seed for production.

Only platform configuration is seeded:
  * the admin login user (from ADMIN_EMAIL / ADMIN_PASSWORD),
  * the six runtime safeguard flags,
  * the deployment environment rows (real health URLs from env).

Repository, pull-request, threat, trace, test, CI and evaluation data are never
seeded — they are created by real integrations at runtime.
"""

from __future__ import annotations

import json

from sqlmodel import Session, select

from config import settings
from db.models import Environment, FineTuneAdapter, User
from db.session import engine
from security.flags import seed_flags


def _seed_admin() -> None:
    with Session(engine) as session:
        existing = session.exec(select(User).where(User.email == settings.admin_email)).first()
        if existing is not None:
            return
        # Lazy import keeps this module free of auth/password dependencies at import time.
        from api.auth import hash_password

        session.add(
            User(
                email=settings.admin_email,
                name="Administrator",
                password_hash=hash_password(settings.admin_password),
            )
        )
        session.commit()


def _seed_environments() -> None:
    configured = {
        "staging": settings.deploy_staging_url,
        "canary": settings.deploy_canary_url,
        "production": settings.deploy_production_url,
    }
    with Session(engine) as session:
        for name, url in configured.items():
            row = session.get(Environment, name)
            if row is None:
                session.add(Environment(name=name, url=url or ""))
            elif row.url != (url or ""):
                row.url = url or ""
                session.add(row)
        session.commit()


def seed_all() -> None:
    seed_flags()
    _seed_admin()
    _seed_environments()
    _seed_adapters()
    _seed_prompt_registry()
    _seed_dataset_registry()


def _seed_adapters() -> None:
    """Register the known fine-tune produced by the Colab workflow.

    This is platform configuration (what was trained and how), not fabricated
    result data: it mirrors ``finetune/README.md`` and lets the Models screen
    show the served adapter's provenance. Health/serving state is read live.
    """
    with Session(engine) as session:
        existing = session.exec(
            select(FineTuneAdapter).where(FineTuneAdapter.tag == "slm-qwen15-sft-v3:q4_k_m")
        ).first()
        if existing is not None:
            return
        session.add(
            FineTuneAdapter(
                tag="slm-qwen15-sft-v3:q4_k_m",
                base_model="unsloth/Qwen2.5-Coder-1.5B-Instruct",
                method="qlora",
                dataset="devslm-se-instructions (chat/JSONL)",
                quant="q4_k_m",
                params=json.dumps({
                    "max_seq_length": 8192,
                    "r": 16,
                    "lora_alpha": 16,
                    "lora_dropout": 0.0,
                    "learning_rate": 2e-4,
                    "optim": "adamw_8bit",
                    "epochs": 1,
                }),
                notes="Trained externally on Google Colab with Unsloth; see finetune/README.md.",
            )
        )
        session.commit()


def _seed_prompt_registry() -> None:
    """Register the six specialist agent system prompts as prompt versions.

    This is platform configuration (the prompts the app actually runs), not
    fabricated data: it mirrors ``agents/graph.py`` so every prompt is versioned
    with a content hash in LLMOps.
    """
    from agents.graph import AGENTS
    from llmops import registry

    with Session(engine) as session:
        for agent in AGENTS:
            registry.register_prompt(
                session,
                f"{agent['id']}.system",
                agent["system_prompt"],
                label="production",
                notes=f"System prompt for the {agent['name']} agent.",
            )


def _seed_dataset_registry() -> None:
    """Register the slm-benchmark-private package the evaluation harness scores.

    Configuration metadata only (name/tasks/source); the live row count is read
    from disk by the evaluation harness when the dataset is present.
    """
    from llmops import registry

    with Session(engine) as session:
        registry.register_dataset(
            session,
            "slm-benchmark-private",
            tasks=[
                "code_generation", "code_refactoring", "unit_test_generation",
                "bug_detection", "code_completion", "code_explanation",
            ],
            source="Kaggle study (humaneval_plus + mbpp_plus derived)",
            split="test",
            description="Private SE benchmark: test/ inputs joined to private/test/ references.",
        )
