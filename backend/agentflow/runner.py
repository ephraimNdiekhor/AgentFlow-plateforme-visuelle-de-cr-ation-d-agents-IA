"""Exécution d'un agent compilé et traduction du flux LangGraph en événements pour le front.

Événements produits (mêmes noms que le flux SSE prévu en Partie 2) :
  node_start  {node_id}                     un bloc du canevas s'allume
  tool_call   {node_id, tool, args, call_id}
  tool_result {node_id, tool, call_id, status, content}
  interrupt   {actions: [{id, name, args}]}  pause avant écriture
  message     {node_id, content}            réponse finale de l'agent
  end         {status, output}
  error       {message}
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command

from .compiler import NOEUD_MODELE, NOEUD_OUTILS, AgentCompile


def texte(contenu: Any) -> str:
    """Normalise le contenu d'un message (str ou liste de blocs, ex. Gemini) en texte."""
    if isinstance(contenu, str):
        return contenu
    if isinstance(contenu, list):
        return "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in contenu)
    return str(contenu)


@dataclass
class ResultatExecution:
    status: str  # "interrupted" | "completed" | "failed"
    events: list[dict] = field(default_factory=list)
    output: str | None = None
    pending: list[dict] | None = None


def _ev(type_: str, **kw) -> dict:
    return {"type": type_, "ts": time.time(), **kw}


def executer(agent: AgentCompile, thread_id: str, *, message: str | None = None,
             decision: dict | None = None,
             on_event: Callable[[dict], None] | None = None) -> ResultatExecution:
    """Démarre (message) ou reprend après validation (decision) une exécution.

    Partie 2 : `on_event` (facultatif) est appelé dès qu'un événement est produit. L'API s'en
    sert pour enregistrer chaque événement aussitôt, ce qui permet au flux SSE de les diffuser
    en direct au canevas (blocs qui s'allument pendant l'exécution).
    """
    config = {"configurable": {"thread_id": thread_id}}
    dernier_ai: AIMessage | None = None
    if decision is not None:
        entree: Any = Command(resume=decision)
        msgs = agent.graph.get_state(config).values.get("messages", [])
        dernier_ai = next((m for m in reversed(msgs) if isinstance(m, AIMessage)), None)
    else:
        entree = {"messages": [HumanMessage(content=message or "")], "iterations": 0}

    events: list[dict] = []

    def emettre(ev: dict) -> None:
        events.append(ev)
        if on_event is not None:
            on_event(ev)

    pending: list[dict] | None = None
    sortie: str | None = None
    try:
        for mode, chunk in agent.graph.stream(entree, config, stream_mode=["tasks", "updates"]):
            if mode == "tasks":
                if "input" in chunk:  # début de tâche
                    for node_id in _blocs_du_noeud(agent, chunk["name"], dernier_ai):
                        emettre(_ev("node_start", node_id=node_id))
                continue
            for noeud, maj in chunk.items():
                if noeud == "__interrupt__":
                    for itr in maj:
                        pending = itr.value.get("actions", []) if isinstance(itr.value, dict) else []
                        emettre(_ev("interrupt", actions=pending))
                    continue
                for msg in (maj or {}).get("messages", []):
                    if isinstance(msg, AIMessage):
                        dernier_ai = msg
                        if msg.tool_calls:
                            for c in msg.tool_calls:
                                emettre(_ev("tool_call", node_id=agent.outil_vers_bloc.get(c["name"]),
                                                  tool=c["name"], args=c["args"], call_id=c["id"]))
                        else:
                            sortie = texte(msg.content)
                            emettre(_ev("message", node_id=agent.agent_id, content=sortie))
                    elif isinstance(msg, ToolMessage):
                        emettre(_ev("tool_result", node_id=agent.outil_vers_bloc.get(msg.name),
                                          tool=msg.name, call_id=msg.tool_call_id,
                                          status=getattr(msg, "status", "success"),
                                          content=texte(msg.content)))
    except Exception as erreur:  # une exception du LLM ou du graphe ne doit pas tuer l'API
        emettre(_ev("error", message=f"{type(erreur).__name__}: {erreur}"))
        emettre(_ev("end", status="failed", output=None))
        return ResultatExecution(status="failed", events=events)

    status = "interrupted" if pending is not None else "completed"
    emettre(_ev("end", status=status, output=sortie))
    return ResultatExecution(status=status, events=events, output=sortie, pending=pending)


def _blocs_du_noeud(agent: AgentCompile, noeud: str, dernier_ai: AIMessage | None) -> list[str]:
    if noeud == NOEUD_MODELE:
        return [agent.agent_id]
    if noeud == NOEUD_OUTILS and dernier_ai is not None:
        vus: list[str] = []
        for c in dernier_ai.tool_calls:
            b = agent.outil_vers_bloc.get(c["name"])
            if b and b not in vus:
                vus.append(b)
        return vus
    return []
