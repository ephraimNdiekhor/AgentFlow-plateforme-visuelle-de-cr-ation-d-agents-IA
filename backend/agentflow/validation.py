"""Validation sémantique du workflow (au-delà du schéma Pydantic).

Renvoie une liste d'erreurs par bloc, utilisée par POST /workflows/{id}/validate
et par le compilateur avant de construire le graphe.
"""
from __future__ import annotations

from pathlib import Path

from .schema import TOOL_TYPES, ValidationIssue, Workflow
from .settings import base_dir


def resoudre_racine(root: str, base: Path | None = None) -> Path:
    p = Path(root)
    return (p if p.is_absolute() else (base or base_dir()) / p).resolve()


def valider_workflow(wf: Workflow, base: Path | None = None) -> list[ValidationIssue]:
    erreurs: list[ValidationIssue] = []

    agents = wf.noeuds("agent")
    if len(agents) != 1:
        erreurs.append(ValidationIssue(message=f"Il faut exactement un bloc Agent (trouvé : {len(agents)})."))
    agent = agents[0] if len(agents) == 1 else None

    if agent is not None:
        if not agent.data.model:
            erreurs.append(ValidationIssue(node_id=agent.id, message="Agent sans modèle."))
        if not any(e.target == agent.id and e.targetHandle != "tools" for e in wf.edges):
            erreurs.append(ValidationIssue(node_id=agent.id, message="Aucune Entrée n'est reliée à l'Agent.", severity="warning"))

    for n in wf.nodes:
        if n.type in TOOL_TYPES:
            relie = any(
                e.source == n.id and agent is not None and e.target == agent.id and e.targetHandle == "tools"
                for e in wf.edges
            )
            if not relie:
                erreurs.append(ValidationIssue(node_id=n.id, message="Outil non relié à la poignée « outils » de l'Agent."))
            if not n.data.root:
                erreurs.append(ValidationIssue(node_id=n.id, message="Dossier racine manquant."))
            elif not resoudre_racine(n.data.root, base).is_dir():
                erreurs.append(ValidationIssue(node_id=n.id, message=f"Dossier inexistant : {n.data.root}"))
        elif n.type == "input":
            if not any(e.source == n.id for e in wf.edges):
                erreurs.append(ValidationIssue(node_id=n.id, message="Entrée reliée à aucun bloc.", severity="warning"))
        elif n.type == "output":
            if not any(e.target == n.id for e in wf.edges):
                erreurs.append(ValidationIssue(node_id=n.id, message="Sortie reliée à aucun bloc.", severity="warning"))

    for e in wf.edges:
        if e.targetHandle == "tools":
            src = wf.noeud(e.source)
            if src.type not in TOOL_TYPES:
                erreurs.append(ValidationIssue(node_id=src.id, message="Seuls les blocs outils se branchent sur la poignée « outils »."))
            if wf.noeud(e.target).type != "agent":
                erreurs.append(ValidationIssue(node_id=e.target, message="La poignée « outils » n'existe que sur l'Agent."))
    return erreurs


def erreurs_bloquantes(issues: list[ValidationIssue]) -> list[ValidationIssue]:
    return [i for i in issues if i.severity == "error"]
