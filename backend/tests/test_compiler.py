"""Tests du compilateur avec des outils factices (indépendants de Tool01/Tool02)."""
import pytest
from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver

from agentflow import compiler as comp
from agentflow.llm import FAKE_MODELS, ScriptedChatModel
from agentflow.runner import executer
from agentflow.schema import Workflow

from copy import deepcopy as clone

JOURNAL = []


def _fausse_fabrique(prefixe):
    def fabrique(config, journal=None):
        @tool(f"{prefixe}_lire")
        def lire(x: str) -> str:
            """Lecture."""
            return f"lu {x}"

        @tool(f"{prefixe}_ecrire")
        def ecrire(x: str) -> str:
            """Écriture."""
            JOURNAL.append(x)
            return f"écrit {x}"

        return [lire] + ([ecrire] if config.allow_write else [])

    return fabrique


@pytest.fixture(autouse=True)
def fausses_fabriques(monkeypatch):
    JOURNAL.clear()
    monkeypatch.setitem(comp.FABRIQUES, "excel_tool", _fausse_fabrique("xl"))
    monkeypatch.setitem(comp.FABRIQUES, "fs_tool", _fausse_fabrique("fichier"))
    monkeypatch.setattr(comp, "WRITE_TOOLS", comp.WRITE_TOOLS | {"xl_ecrire", "fichier_ecrire"})


def _wf(wf_demo, steps, **agent_data):
    d = clone(wf_demo)
    FAKE_MODELS["test"] = lambda: ScriptedChatModel(steps=steps)
    d["nodes"][1]["data"].update({"provider": "fake", "model": "test", **agent_data})
    return Workflow.model_validate(d)


def _appel(nom, x="a", i="1"):
    return {"name": nom, "args": {"x": x}, "id": f"c{i}", "type": "tool_call"}


def test_graphe_compile_et_outils_relies(wf_demo, base):
    a = comp.compiler(_wf(wf_demo, []), InMemorySaver())
    assert set(a.graph.get_graph().nodes) >= {"modele", "validation", "outils"}
    assert a.outil_vers_bloc == {"xl_lire": "excel", "xl_ecrire": "excel", "fichier_lire": "fs", "fichier_ecrire": "fs"}
    assert a.ecritures_a_valider == {"xl_ecrire", "fichier_ecrire"}


def test_workflow_invalide_refuse(wf_demo, base):
    d = clone(wf_demo)
    d["nodes"][2]["data"]["root"] = "nulle/part"
    with pytest.raises(comp.WorkflowInvalide, match="Dossier inexistant"):
        comp.compiler(Workflow.model_validate(d), InMemorySaver())


def test_outil_non_relie_pas_donne_au_modele(wf_demo, base):
    d = _wf(wf_demo, []).model_dump()
    d["edges"] = [e for e in d["edges"] if e["source"] != "fs"]
    d["nodes"] = [n for n in d["nodes"] if n["id"] != "fs"]
    a = comp.compiler(Workflow.model_validate(d), InMemorySaver())
    assert set(a.outil_vers_bloc) == {"xl_lire", "xl_ecrire"}


def test_ecriture_interdite_si_allow_write_false(wf_demo, base):
    d = _wf(wf_demo, []).model_dump()
    d["nodes"][2]["data"]["allow_write"] = False
    a = comp.compiler(Workflow.model_validate(d), InMemorySaver())
    assert "xl_ecrire" not in a.outil_vers_bloc


def test_lecture_sans_interruption(wf_demo, base):
    wf = _wf(wf_demo, [AIMessage(content="", tool_calls=[_appel("xl_lire")]), AIMessage(content="fini")])
    r = executer(comp.compiler(wf, InMemorySaver()), "t1", message="go")
    assert r.status == "completed" and r.output == "fini"
    types = [e["type"] for e in r.events]
    assert types.count("interrupt") == 0
    assert {"node_start", "tool_call", "tool_result", "message", "end"} <= set(types)
    assert any(e["type"] == "node_start" and e["node_id"] == "excel" for e in r.events)


def test_ecriture_interrompt_puis_reprend(wf_demo, base):
    wf = _wf(wf_demo, [AIMessage(content="", tool_calls=[_appel("xl_ecrire", "z")]), AIMessage(content="fini")])
    saver = InMemorySaver()
    r = executer(comp.compiler(wf, saver), "t2", message="go")
    assert r.status == "interrupted"
    assert r.pending == [{"id": "c1", "name": "xl_ecrire", "args": {"x": "z"}}]
    assert JOURNAL == []                       # rien n'est écrit avant la décision
    # reprise avec un graphe recompilé (comme le fait l'API)
    r2 = executer(comp.compiler(wf, saver), "t2", decision={"approve": True})
    assert r2.status == "completed" and JOURNAL == ["z"]


def test_ecriture_refusee(wf_demo, base):
    wf = _wf(wf_demo, [AIMessage(content="", tool_calls=[_appel("xl_ecrire", "z"), _appel("xl_lire", i="2")]),
                       AIMessage(content="ok, je n'écris pas")])
    saver = InMemorySaver()
    executer(comp.compiler(wf, saver), "t3", message="go")
    r = executer(comp.compiler(wf, saver), "t3", decision={"approve": False, "comment": "pas maintenant"})
    assert r.status == "completed" and JOURNAL == []
    resultats = {e["tool"]: e for e in r.events if e["type"] == "tool_result"}
    assert resultats["xl_ecrire"]["status"] == "error"
    assert "refusée par l'utilisateur : pas maintenant" in resultats["xl_ecrire"]["content"]


def test_sans_validation_humaine_pas_d_interruption(wf_demo, base):
    d = _wf(wf_demo, [AIMessage(content="", tool_calls=[_appel("xl_ecrire")]), AIMessage(content="fini")]).model_dump()
    d["nodes"][2]["data"]["human_review"] = False
    r = executer(comp.compiler(Workflow.model_validate(d), InMemorySaver()), "t4", message="go")
    assert r.status == "completed" and JOURNAL == ["a"]


def test_max_iterations(wf_demo, base):
    boucle = [AIMessage(content="", tool_calls=[_appel("xl_lire", i=str(k))]) for k in range(10)]
    r = executer(comp.compiler(_wf(wf_demo, boucle, max_iterations=3), InMemorySaver()), "t5", message="go")
    assert r.status == "completed" and "maximal d'itérations" in r.output


def test_erreur_du_modele_ne_tue_pas_l_execution(wf_demo, base):
    def plante(messages):
        raise RuntimeError("quota dépassé")

    r = executer(comp.compiler(_wf(wf_demo, [plante]), InMemorySaver()), "t6", message="go")
    assert r.status == "failed" and "quota dépassé" in r.events[-2]["message"]
