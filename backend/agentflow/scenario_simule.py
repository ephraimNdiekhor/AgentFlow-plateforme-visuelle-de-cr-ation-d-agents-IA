"""Modèle simulé qui joue le scénario de démonstration imposé, sans réseau.

Il se comporte comme un LLM discipliné : il lit vraiment les feuilles via Tool01, calcule
les moyennes à partir des résultats d'outils présents dans l'historique, puis demande les
écritures une par une (chacune passe par la validation humaine).

Utilisé par le test de bout en bout et par `scripts/run_demo.py --fake` pour répéter la démo.
"""
from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, ToolMessage

from .llm import FAKE_MODELS, ScriptedChatModel

FICHIER = "notes_M2GL.xlsx"
RESULTATS = "resultats.xlsx"
CHEMIN_FS = "data/notes_M2GL.xlsx"  # même fichier vu depuis la racine de l'outil Fichiers
NOM_MODELE = "scenario-notes"

_n = 0


def _appel(nom: str, **args: Any) -> dict:
    global _n
    _n += 1
    return {"name": nom, "args": args, "id": f"call_{nom}_{_n}", "type": "tool_call"}


def _resultats(messages: list[BaseMessage]) -> dict[str, Any]:
    """Résultats de lecture (excel_lire_plage) indexés par feuille, depuis l'historique."""
    appels = {}
    for m in messages:
        if isinstance(m, AIMessage):
            for c in m.tool_calls:
                appels[c["id"]] = c
    lus = {}
    for m in messages:
        if isinstance(m, ToolMessage) and m.name == "excel_lire_plage":
            feuille = appels[m.tool_call_id]["args"]["feuille"]
            contenu = m.content if isinstance(m.content, str) else str(m.content)
            lus[feuille] = _extraire_tableau(contenu)
    return lus


def _extraire_tableau(contenu: str) -> list[list[Any]]:
    """Accepte un tableau JSON brut ou un objet JSON qui en contient un (clé valeurs/values/lignes)."""
    debut = contenu.find("[") if not contenu.lstrip().startswith("{") else contenu.find("{")
    data = json.loads(contenu[debut:])
    if isinstance(data, dict):
        for cle in ("valeurs", "values", "lignes", "rows", "data"):
            if cle in data:
                return data[cle]
        raise ValueError(f"Tableau introuvable dans : {contenu[:200]}")
    return data


def _note(v: Any) -> float:
    return float(v) if isinstance(v, (int, float)) else 0.0  # ABS (ou vide) compte 0


def calculer(lus: dict[str, list[list[Any]]]):
    """Renvoie (moyennes par feuille {feuille: [moy...]}, classement [(rang, mat, prenom, nom, moy)])."""
    infos = [l for l in lus["Infos"] if l and l[0] != "Matière" and l[1] is not None]
    coefs = {l[2]: float(l[1]) for l in infos}
    par_feuille: dict[str, list[float]] = {}
    etudiants: dict[str, dict] = {}
    for feuille in coefs:
        lignes = lus[feuille][1:]
        par_feuille[feuille] = []
        for mat, prenom, nom, cc, exam, *_ in lignes:
            moy = round(0.4 * _note(cc) + 0.6 * _note(exam), 2)
            par_feuille[feuille].append(moy)
            e = etudiants.setdefault(mat, {"prenom": prenom, "nom": nom, "somme": 0.0})
            e["somme"] += moy * coefs[feuille]
    total = sum(coefs.values())
    generales = sorted(
        ((mat, e["prenom"], e["nom"], round(e["somme"] / total, 2)) for mat, e in etudiants.items()),
        key=lambda t: (-t[3], t[0]),
    )
    classement, rang_prec, moy_prec = [], 0, None
    for i, (mat, prenom, nom, moy) in enumerate(generales, start=1):
        rang = rang_prec if moy == moy_prec else i
        classement.append((rang, mat, prenom, nom, moy))
        rang_prec, moy_prec = rang, moy
    return par_feuille, classement


def etapes() -> list:
    def lire_tout(messages):
        # La réponse de excel_lister_feuilles donne les feuilles ; on lit Infos puis chaque matière.
        return AIMessage(content="", tool_calls=[_appel("excel_lire_plage", fichier=FICHIER, feuille="Infos", plage="A4:C9")] + [
            _appel("excel_lire_plage", fichier=FICHIER, feuille=f, plage="A1:E26")
            for f in ("Agents IA", "Génie logiciel avancé", "Architecture logicielle",
                      "Bases de données avancées", "Gestion de projet")
        ])

    def ecrire_moyennes(messages):
        par_feuille, _ = calculer(_resultats(messages))
        appels = []
        for feuille, moys in par_feuille.items():
            cellules = {"F1": "Moyenne", **{f"F{i}": m for i, m in enumerate(moys, start=2)}}
            appels.append(_appel("excel_ecrire_cellules", fichier=FICHIER, feuille=feuille, cellules=cellules))
        return AIMessage(content="J'ajoute la colonne Moyenne dans chaque feuille matière.", tool_calls=appels)

    def creer_resultats(messages):
        return AIMessage(content="Je crée le classeur des résultats.", tool_calls=[_appel(
            "excel_creer_classeur", fichier=RESULTATS,
            feuilles={"Classement": ["Rang", "Matricule", "Prénom", "Nom", "Moyenne générale"]})])

    def ecrire_classement(messages):
        _, classement = calculer(_resultats(messages))
        cellules = {}
        for i, ligne in enumerate(classement, start=2):
            for col, v in zip("ABCDE", ligne):
                cellules[f"{col}{i}"] = v
        return AIMessage(content="J'écris le classement.", tool_calls=[_appel(
            "excel_ecrire_cellules", fichier=RESULTATS, feuille="Classement", cellules=cellules)])

    def resume(messages):
        _, classement = calculer(_resultats(messages))
        refus = [m for m in messages if isinstance(m, ToolMessage) and "refusée" in str(m.content)]
        tete = ", ".join(f"{p} {n} ({m})" for _, _, p, n, m in classement[:3])
        texte = (
            "## Résumé\n"
            f"- **Modifié** : `{FICHIER}`, colonne *Moyenne* (F) ajoutée dans les 5 feuilles matière.\n"
            f"- **Créé** : `{RESULTATS}`, feuille *Classement* ({len(classement)} étudiants). Podium : {tete}.\n"
            "- **Créé** : dossier `archives/`.\n"
            f"- **Déplacé** : `{CHEMIN_FS}` vers `archives/{FICHIER}`.\n"
        )
        if refus:
            texte += f"\n{len(refus)} action(s) refusée(s) par l'utilisateur : non effectuée(s).\n"
        return AIMessage(content=texte)

    return [
        AIMessage(content="", tool_calls=[_appel("excel_lister_feuilles", fichier=FICHIER)]),
        lire_tout,
        ecrire_moyennes,
        creer_resultats,
        ecrire_classement,
        AIMessage(content="", tool_calls=[_appel("fs_creer_dossier", dossier="archives")]),
        AIMessage(content="", tool_calls=[_appel("fs_deplacer", source=CHEMIN_FS, destination=f"archives/{FICHIER}")]),
        resume,
    ]


def enregistrer() -> str:
    """Enregistre le modèle simulé sous provider="fake", model="scenario-notes"."""
    FAKE_MODELS[NOM_MODELE] = lambda: ScriptedChatModel(steps=etapes())
    return NOM_MODELE
