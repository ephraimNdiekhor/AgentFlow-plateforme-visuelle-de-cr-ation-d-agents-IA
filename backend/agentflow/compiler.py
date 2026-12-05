"""Compilateur : workflow JSON validé -> graphe LangGraph exécutable.

Graphe : START -> modele -> (validation -> outils -> modele)* -> END
  - modele     : appelle le LLM avec les outils liés ;
  - validation : interrupt() si le lot d'appels contient une écriture soumise à validation humaine ;
  - outils     : ToolNode qui exécute les appels.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Annotated, Any, Callable, Literal, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langgraph.types import Command, interrupt

from .llm import creer_modele
from .schema import AgentData, ValidationIssue, Workflow
from .validation import erreurs_bloquantes, resoudre_racine, valider_workflow

# Fonctions qui écrivent (sujet, section 4). Sert de repli si un outil n'a pas metadata["ecrit"].
WRITE_TOOLS = {
    "excel_ecrire_cellules", "excel_ajouter_feuille", "excel_creer_classeur",
    "fs_ecrire_texte", "fs_creer_dossier", "fs_deplacer", "fs_supprimer",
}

NOEUD_MODELE, NOEUD_VALIDATION, NOEUD_OUTILS = "modele", "validation", "outils"


def _fabrique_excel(config, journal=None):
    from .tools.excel_tool import fabrique_excel

    return fabrique_excel(config, journal=journal)


def _fabrique_fs(config, journal=None):
    from .tools.fs_tool import fabrique_fs

    return fabrique_fs(config, journal=journal)


FABRIQUES: dict[str, Callable[..., list[BaseTool]]] = {
    "excel_tool": _fabrique_excel,
    "fs_tool": _fabrique_fs,
}


class Etat(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    iterations: int


class WorkflowInvalide(ValueError):
    def __init__(self, issues):
        self.issues = issues
        super().__init__("; ".join(f"[{i.node_id or 'workflow'}] {i.message}" for i in issues))


@dataclass
class AgentCompile:
    """Graphe compilé + correspondances utiles pour traduire les événements vers le canevas."""

    graph: Any
    agent_id: str
    outil_vers_bloc: dict[str, str] = field(default_factory=dict)
    ecritures_a_valider: set[str] = field(default_factory=set)


def _est_ecriture(outil: BaseTool) -> bool:
    meta = outil.metadata or {}
    return bool(meta.get("ecrit", outil.name in WRITE_TOOLS))


def _config_avec_racine_absolue(data):
    """Copie de la config du bloc avec root résolu contre AGENTFLOW_BASE_DIR."""
    return data.model_copy(update={"root": str(resoudre_racine(data.root))})


def compiler(wf: Workflow, checkpointer=None, journal: Callable[[dict], None] | None = None) -> AgentCompile:
    issues = erreurs_bloquantes(valider_workflow(wf))
    if issues:
        raise WorkflowInvalide(issues)

    agent = wf.noeud_unique("agent")
    outils: list[BaseTool] = []
    outil_vers_bloc: dict[str, str] = {}
    a_valider: set[str] = set()
    for bloc in wf.relies_a(agent.id, poignee="tools"):
        for o in FABRIQUES[bloc.type](_config_avec_racine_absolue(bloc.data), journal=journal):
            if o.name in outil_vers_bloc:
                # HYPOTHÈSE : deux blocs du même type sur un agent créeraient des noms en double.
                raise WorkflowInvalide([ValidationIssue(node_id=bloc.id, message=f"Outil en double : {o.name}")])
            outils.append(o)
            outil_vers_bloc[o.name] = bloc.id
            meta = o.metadata or {}
            if _est_ecriture(o) and meta.get("validation_humaine", bloc.data.human_review):
                a_valider.add(o.name)

    modele = creer_modele(agent.data)
    if outils:
        modele = modele.bind_tools(outils)

    graphe = StateGraph(Etat)
    graphe.add_node(NOEUD_MODELE, appeler_modele(modele, agent.data))
    graphe.add_node(NOEUD_VALIDATION, valider_ecritures(a_valider))
    graphe.add_node(NOEUD_OUTILS, executer_outils_en_sequence(ToolNode(outils, handle_tool_errors=True)))
    graphe.add_edge(START, NOEUD_MODELE)
    graphe.add_conditional_edges(NOEUD_MODELE, aiguiller, [NOEUD_VALIDATION, END])
    graphe.add_edge(NOEUD_OUTILS, NOEUD_MODELE)
    # validation -> outils (approuvé) ou -> modele (refusé) via Command(goto=...)
    return AgentCompile(
        graph=graphe.compile(checkpointer=checkpointer),
        agent_id=agent.id,
        outil_vers_bloc=outil_vers_bloc,
        ecritures_a_valider=a_valider,
    )


def appeler_modele(modele, data: AgentData):
    systeme = SystemMessage(content=data.system_prompt) if data.system_prompt else None

    def noeud(etat: Etat) -> dict:
        n = etat.get("iterations", 0)
        if n >= data.max_iterations:
            return {"messages": [AIMessage(content=(
                f"Arrêt : nombre maximal d'itérations atteint ({data.max_iterations})."))]}
        messages = ([systeme] if systeme else []) + list(etat["messages"])
        return {"messages": [modele.invoke(messages)], "iterations": n + 1}

    return noeud


def executer_outils_en_sequence(tool_node: ToolNode):
    """Exécute les appels d'un même lot un par un, dans l'ordre demandé par le modèle.

    ToolNode les lance en parallèle par défaut : cinq excel_ecrire_cellules sur le même
    classeur se marchaient dessus (écritures perdues, fichier temporaire introuvable).
    L'ordre compte aussi pour « créer le dossier puis y déplacer le fichier ».
    """

    def noeud(etat: Etat) -> dict:
        dernier = etat["messages"][-1]
        resultats = []
        for appel in dernier.tool_calls:
            seul = dernier.model_copy(update={"tool_calls": [appel]})
            resultats += tool_node.invoke({"messages": [seul]})["messages"]
        return {"messages": resultats}

    return noeud


def aiguiller(etat: Etat) -> Literal["validation", "__end__"]:
    dernier = etat["messages"][-1]
    if isinstance(dernier, AIMessage) and dernier.tool_calls:
        return NOEUD_VALIDATION
    return END


def valider_ecritures(a_valider: set[str]):
    def noeud(etat: Etat) -> Command[Literal["outils", "modele"]]:
        appels = etat["messages"][-1].tool_calls
        sensibles = [c for c in appels if c["name"] in a_valider]
        if not sensibles:
            return Command(goto=NOEUD_OUTILS)
        # Pause : le front (ou l'API) reprend avec Command(resume={"approve": bool, "comment": str})
        decision = interrupt({
            "type": "validation_ecriture",
            "actions": [{"id": c["id"], "name": c["name"], "args": c["args"]} for c in sensibles],
        })
        if isinstance(decision, dict) and decision.get("approve"):
            return Command(goto=NOEUD_OUTILS)
        motif = (decision or {}).get("comment") if isinstance(decision, dict) else None
        refus = [
            ToolMessage(
                tool_call_id=c["id"], name=c["name"], status="error",
                content=(f"Action refusée par l'utilisateur{' : ' + motif if motif else ''}."
                         if c["name"] in a_valider else
                         "Non exécuté : le lot contenait une écriture refusée par l'utilisateur."),
            )
            for c in appels
        ]
        return Command(goto=NOEUD_MODELE, update={"messages": refus})

    return noeud
