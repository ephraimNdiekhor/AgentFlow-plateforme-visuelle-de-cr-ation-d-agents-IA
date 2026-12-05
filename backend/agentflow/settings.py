"""Réglages lus dans l'environnement."""
from __future__ import annotations

import os
from pathlib import Path


def base_dir() -> Path:
    """Dossier de base contre lequel les racines relatives des blocs sont résolues.

    HYPOTHÈSE : les racines du JSON (ex. "workspace/data") sont relatives à ce dossier,
    qui vaut AGENTFLOW_BASE_DIR ou, à défaut, le dossier courant.
    """
    return Path(os.environ.get("AGENTFLOW_BASE_DIR", ".")).resolve()


def db_url() -> str:
    return os.environ.get("AGENTFLOW_DB_URL", "sqlite:///./agentflow.db")


def checkpoint_path() -> str:
    return os.environ.get("AGENTFLOW_CHECKPOINT_DB", "./checkpoints.db")
