import copy
import json
import shutil
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
EXAMPLES = BACKEND / "examples"


@pytest.fixture
def base(tmp_path, monkeypatch):
    """Dossier de base isolé contenant workspace/data/notes_M2GL.xlsx (copie)."""
    shutil.copytree(EXAMPLES / "workspace", tmp_path / "workspace")
    monkeypatch.setenv("AGENTFLOW_BASE_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def wf_demo() -> dict:
    """JSON du scénario de démo, avec le modèle simulé à la place de Gemini."""
    from agentflow import scenario_simule

    wf = json.loads((EXAMPLES / "wf-notes.json").read_text(encoding="utf-8"))
    agent = next(n for n in wf["nodes"] if n["type"] == "agent")
    agent["data"]["provider"] = "fake"
    agent["data"]["model"] = scenario_simule.enregistrer()
    return wf


@pytest.fixture
def client(base, tmp_path):
    from fastapi.testclient import TestClient

    from agentflow.api import create_app

    app = create_app(db_url=f"sqlite:///{tmp_path / 'agentflow.db'}", checkpoint_path=str(tmp_path / "ckpt.db"))
    with TestClient(app) as c:
        yield c


def clone(d):
    return copy.deepcopy(d)
