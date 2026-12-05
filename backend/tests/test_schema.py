import pytest
from pydantic import ValidationError

from agentflow.schema import Workflow
from agentflow.validation import valider_workflow

from copy import deepcopy as clone


def test_le_json_du_sujet_est_valide(wf_demo, base):
    wf = Workflow.model_validate(wf_demo)
    assert [n.id for n in wf.relies_a("agent", poignee="tools")] == ["excel", "fs"]
    assert [i for i in valider_workflow(wf) if i.severity == "error"] == []


def test_champs_react_flow_conserves(wf_demo):
    d = clone(wf_demo)
    d["nodes"][0]["selected"] = True
    d["nodes"][0]["width"] = 180
    out = Workflow.model_validate(d).model_dump(mode="json")
    assert out["nodes"][0]["selected"] is True and out["nodes"][0]["width"] == 180


def test_type_de_bloc_inconnu_refuse(wf_demo):
    d = clone(wf_demo)
    d["nodes"][0]["type"] = "webhook"
    with pytest.raises(ValidationError):
        Workflow.model_validate(d)


def test_lien_vers_bloc_inconnu_refuse(wf_demo):
    d = clone(wf_demo)
    d["edges"].append({"source": "fantome", "target": "agent"})
    with pytest.raises(ValidationError, match="bloc inconnu"):
        Workflow.model_validate(d)


def test_outil_sans_racine_refuse_par_le_schema(wf_demo):
    d = clone(wf_demo)
    del d["nodes"][2]["data"]["root"]
    with pytest.raises(ValidationError):
        Workflow.model_validate(d)


def _messages(d):
    return {(i.node_id, i.message) for i in valider_workflow(Workflow.model_validate(d)) if i.severity == "error"}


def test_erreurs_par_bloc(wf_demo, base):
    d = clone(wf_demo)
    d["nodes"][1]["data"]["model"] = ""                                   # agent sans modèle
    d["edges"] = [e for e in d["edges"] if e["source"] != "fs"]            # outil non relié
    d["nodes"][2]["data"]["root"] = "workspace/inexistant"                 # dossier inexistant
    msgs = _messages(d)
    assert ("agent", "Agent sans modèle.") in msgs
    assert ("fs", "Outil non relié à la poignée « outils » de l'Agent.") in msgs
    assert ("excel", "Dossier inexistant : workspace/inexistant") in msgs


def test_un_seul_agent(wf_demo, base):
    d = clone(wf_demo)
    d["nodes"].append({**clone(d["nodes"][1]), "id": "agent2"})
    assert any("exactement un bloc Agent" in m for _, m in _messages(d))


def test_outil_branche_hors_poignee_tools(wf_demo, base):
    d = clone(wf_demo)
    for e in d["edges"]:
        if e["source"] == "excel":
            e["targetHandle"] = None
    assert ("excel", "Outil non relié à la poignée « outils » de l'Agent.") in _messages(d)
