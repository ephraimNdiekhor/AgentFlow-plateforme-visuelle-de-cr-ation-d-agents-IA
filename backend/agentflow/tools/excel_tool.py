"""Tool01 — Excel (openpyxl).

La fabrique reçoit la configuration du bloc et renvoie des outils LangChain liés
à son dossier racine. Le modèle ne choisit jamais la racine.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Union

from langchain_core.tools import BaseTool
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter, range_boundaries
from openpyxl.utils.cell import column_index_from_string, coordinate_from_string
from openpyxl.utils.exceptions import CellCoordinatesException
from pydantic import BaseModel, Field

from agentflow.tools.sandbox import (
    ErreurOutil,
    Journal,
    chemin_sur,
    creer_outil,
    fichier_temporaire,
    lire_option,
    racine_depuis,
    relatif_a,
    verifier_extension,
    verrou_fichiers,
)

# Hypothèses (à confirmer par le groupe) : seuls les .xlsx sont acceptés
# (.xlsm perdrait ses macros à l'enregistrement), 20 Mo maximum par classeur,
# 5 000 cellules au plus par écriture, formules refusées à l'écriture.
EXTENSIONS_EXCEL = frozenset({".xlsx"})
MAX_LIGNES = 500
MAX_COLONNES = 100
MAX_CELLULES_ECRITES = 5000
TAILLE_MAX_OCTETS = 20 * 1024 * 1024
MAX_FEUILLES = 50

NOTE_CACHE = (
    "Valeurs lues en cache (data_only=True) : openpyxl ne calcule pas les formules ; "
    "une cellule à formule jamais recalculée par Excel vaut null. "
    "Faites les calculs vous-même."
)

_CARACTERES_INTERDITS_FEUILLE = re.compile(r"[\[\]:*?/\\]")

ValeurCellule = Union[bool, int, float, str, None]


# --------------------------------------------------------------------------- #
# Schémas des arguments (ce que voit le modèle)
# --------------------------------------------------------------------------- #


class ArgsListerFeuilles(BaseModel):
    fichier: str = Field(description="Chemin du classeur relatif au dossier de travail, ex. notes_M2GL.xlsx")


class ArgsLirePlage(BaseModel):
    fichier: str = Field(description="Chemin du classeur relatif au dossier de travail")
    feuille: str = Field(description="Nom exact de la feuille")
    plage: str = Field(description="Plage au format A1, ex. A1:F40 ou A1:E26")


class ArgsEcrireCellules(BaseModel):
    fichier: str = Field(description="Chemin du classeur existant, relatif au dossier de travail")
    feuille: str = Field(description="Nom exact de la feuille")
    cellules: dict[str, ValeurCellule] = Field(
        description='Cellules à écrire, ex. {"F1": "Moyenne", "F2": 14.5}. Pas de formules.'
    )


class ArgsAjouterFeuille(BaseModel):
    fichier: str = Field(description="Chemin du classeur existant, relatif au dossier de travail")
    nom: str = Field(description="Nom de la nouvelle feuille (31 caractères au plus)")
    en_tetes: list[str] = Field(default_factory=list, description="En-têtes écrits en ligne 1")


class ArgsCreerClasseur(BaseModel):
    fichier: str = Field(description="Chemin du nouveau classeur .xlsx, relatif au dossier de travail")
    feuilles: dict[str, list[str]] = Field(
        description='Feuilles à créer et leurs en-têtes, ex. {"Classement": ["Rang", "Matricule", "Moyenne"]}'
    )


# --------------------------------------------------------------------------- #
# Aides
# --------------------------------------------------------------------------- #


def _classeur_existant(racine: Path, fichier: str) -> Path:
    chemin = chemin_sur(racine, fichier)
    verifier_extension(chemin, EXTENSIONS_EXCEL, fichier)
    if not chemin.is_file():
        raise ErreurOutil(f"Fichier introuvable : {fichier}")
    if chemin.stat().st_size > TAILLE_MAX_OCTETS:
        raise ErreurOutil(f"Classeur trop volumineux (> {TAILLE_MAX_OCTETS // (1024 * 1024)} Mo) : {fichier}")
    return chemin


def _feuille(classeur, nom: str):
    if nom not in classeur.sheetnames:
        raise ErreurOutil(
            f"Feuille inconnue : {nom} (feuilles : {', '.join(classeur.sheetnames)})"
        )
    return classeur[nom]


def _verifier_nom_feuille(nom: str) -> None:
    if not nom or not nom.strip():
        raise ErreurOutil("Nom de feuille vide")
    if len(nom) > 31:
        raise ErreurOutil(f"Nom de feuille trop long (31 caractères au plus) : {nom}")
    if _CARACTERES_INTERDITS_FEUILLE.search(nom) or nom.startswith("'") or nom.endswith("'"):
        raise ErreurOutil(f"Nom de feuille invalide (caractères interdits [ ] : * ? / \\ ') : {nom}")


def _verifier_coordonnee(coordonnee: str) -> str:
    try:
        colonne, ligne = coordinate_from_string(coordonnee.strip().upper())
        indice_colonne = column_index_from_string(colonne)
    except (ValueError, TypeError, CellCoordinatesException):
        raise ErreurOutil(f"Cellule invalide : {coordonnee}") from None
    if not (1 <= ligne <= 1_048_576 and 1 <= indice_colonne <= 16_384):
        raise ErreurOutil(f"Cellule invalide : {coordonnee}")
    return f"{colonne}{ligne}"


def _verifier_valeur(coordonnee: str, valeur: ValeurCellule) -> None:
    if isinstance(valeur, str) and valeur.lstrip().startswith("="):
        raise ErreurOutil(
            f"Formule refusée en {coordonnee} : écrivez la valeur calculée, pas une formule"
        )


def _enregistrer(classeur, chemin: Path) -> None:
    """Écriture atomique : fichier temporaire dans le même dossier, puis remplacement."""
    temporaire = fichier_temporaire(chemin)
    try:
        classeur.save(temporaire)
        os.replace(temporaire, chemin)
    finally:
        if temporaire.exists():
            temporaire.unlink()


# --------------------------------------------------------------------------- #
# Fabrique
# --------------------------------------------------------------------------- #


def fabrique_excel(config: Any, journal: Journal | None = None) -> list[BaseTool]:
    """Renvoie les outils Tool01 liés au dossier racine de ``config``.

    ``config`` : objet ou dict avec ``root``, ``allow_write`` (défaut False)
    et ``human_review`` (défaut True).
    """
    racine = racine_depuis(config)
    allow_write = bool(lire_option(config, "allow_write", False))
    human_review = bool(lire_option(config, "human_review", True))

    def excel_lister_feuilles(fichier: str) -> str:
        chemin = _classeur_existant(racine, fichier)
        classeur = load_workbook(chemin, data_only=True)
        feuilles = [
            {
                "nom": ws.title,
                "dimensions": ws.dimensions,
                "lignes": ws.max_row,
                "colonnes": ws.max_column,
            }
            for ws in classeur.worksheets
        ]
        return json.dumps(
            {"fichier": relatif_a(racine, chemin), "feuilles": feuilles, "note": NOTE_CACHE},
            ensure_ascii=False,
        )

    def excel_lire_plage(fichier: str, feuille: str, plage: str) -> str:
        chemin = _classeur_existant(racine, fichier)
        try:
            min_col, min_row, max_col, max_row = range_boundaries(plage.strip().upper())
        except (ValueError, TypeError, CellCoordinatesException):
            raise ErreurOutil(f"Plage invalide : {plage} (format attendu : A1:F40)") from None
        classeur = load_workbook(chemin, data_only=True, read_only=True)
        try:
            ws = _feuille(classeur, feuille)
            min_row = min_row or 1
            min_col = min_col or 1
            max_row = max_row or (ws.max_row or min_row)
            max_col = max_col or (ws.max_column or min_col)
            tronque_colonnes = max_col - min_col + 1 > MAX_COLONNES
            max_col = min(max_col, min_col + MAX_COLONNES - 1)
            tronque = max_row - min_row + 1 > MAX_LIGNES
            max_row_lu = min(max_row, min_row + MAX_LIGNES - 1)
            valeurs = [
                list(ligne)
                for ligne in ws.iter_rows(
                    min_row=min_row, max_row=max_row_lu,
                    min_col=min_col, max_col=max_col, values_only=True,
                )
            ]
        finally:
            classeur.close()
        reponse: dict[str, Any] = {
            "feuille": feuille,
            "plage": f"{get_column_letter(min_col)}{min_row}:{get_column_letter(max_col)}{max_row_lu}",
            "valeurs": valeurs,
            "note": NOTE_CACHE,
        }
        if tronque or tronque_colonnes:
            reponse["tronque"] = (
                f"Résultat limité à {MAX_LIGNES} lignes et {MAX_COLONNES} colonnes : "
                "relancez sur la suite de la plage."
            )
        return json.dumps(reponse, default=str, ensure_ascii=False)

    def excel_ecrire_cellules(fichier: str, feuille: str, cellules: dict[str, ValeurCellule]) -> str:
        if not cellules:
            raise ErreurOutil("Aucune cellule à écrire")
        if len(cellules) > MAX_CELLULES_ECRITES:
            raise ErreurOutil(f"Trop de cellules en un appel ({len(cellules)} > {MAX_CELLULES_ECRITES})")
        a_ecrire = {}
        for coordonnee, valeur in cellules.items():
            propre = _verifier_coordonnee(coordonnee)
            _verifier_valeur(propre, valeur)
            a_ecrire[propre] = valeur
        chemin = _classeur_existant(racine, fichier)
        with verrou_fichiers(chemin):
            # Pas de data_only ici : on conserve les formules existantes du classeur.
            classeur = load_workbook(chemin)
            ws = _feuille(classeur, feuille)
            for coordonnee, valeur in a_ecrire.items():
                ws[coordonnee] = valeur
            _enregistrer(classeur, chemin)
        return f"{len(a_ecrire)} cellule(s) écrite(s) dans {relatif_a(racine, chemin)} / {feuille}"

    def excel_ajouter_feuille(fichier: str, nom: str, en_tetes: list[str] | None = None) -> str:
        _verifier_nom_feuille(nom)
        chemin = _classeur_existant(racine, fichier)
        with verrou_fichiers(chemin):
            return _ajouter_feuille(chemin, nom, en_tetes)

    def _ajouter_feuille(chemin: Path, nom: str, en_tetes: list[str] | None) -> str:
        classeur = load_workbook(chemin)
        if nom.lower() in (n.lower() for n in classeur.sheetnames):
            raise ErreurOutil(f"La feuille existe déjà : {nom}")
        if len(classeur.sheetnames) >= MAX_FEUILLES:
            raise ErreurOutil(f"Trop de feuilles (maximum {MAX_FEUILLES})")
        ws = classeur.create_sheet(nom)
        for i, titre in enumerate(en_tetes or [], start=1):
            _verifier_valeur(f"{get_column_letter(i)}1", titre)
            ws.cell(row=1, column=i, value=titre).font = Font(bold=True)
        _enregistrer(classeur, chemin)
        return f"Feuille « {nom} » ajoutée à {relatif_a(racine, chemin)} avec {len(en_tetes or [])} en-tête(s)"

    def excel_creer_classeur(fichier: str, feuilles: dict[str, list[str]]) -> str:
        chemin = chemin_sur(racine, fichier)
        verifier_extension(chemin, EXTENSIONS_EXCEL, fichier)
        if chemin.exists():
            raise ErreurOutil(f"Le fichier existe déjà : {fichier} (pas d'écrasement)")
        if not feuilles:
            raise ErreurOutil("Indiquez au moins une feuille")
        if len(feuilles) > MAX_FEUILLES:
            raise ErreurOutil(f"Trop de feuilles (maximum {MAX_FEUILLES})")
        vus = set()
        for nom in feuilles:
            _verifier_nom_feuille(nom)
            if nom.lower() in vus:
                raise ErreurOutil(f"Feuille en double : {nom}")
            vus.add(nom.lower())
        with verrou_fichiers(chemin):
            if chemin.exists():
                raise ErreurOutil(f"Le fichier existe déjà : {fichier} (pas d'écrasement)")
            return _creer_classeur(chemin, feuilles)

    def _creer_classeur(chemin: Path, feuilles: dict[str, list[str]]) -> str:
        classeur = Workbook()
        classeur.remove(classeur.active)
        for nom, en_tetes in feuilles.items():
            ws = classeur.create_sheet(nom)
            for i, titre in enumerate(en_tetes or [], start=1):
                _verifier_valeur(f"{get_column_letter(i)}1", titre)
                ws.cell(row=1, column=i, value=titre).font = Font(bold=True)
        chemin.parent.mkdir(parents=True, exist_ok=True)
        _enregistrer(classeur, chemin)
        return relatif_a(racine, chemin)

    lecture = [
        creer_outil(
            excel_lister_feuilles,
            nom="excel_lister_feuilles",
            description="Liste les feuilles d'un classeur Excel (.xlsx) avec leurs dimensions.",
            schema=ArgsListerFeuilles, ecrit=False, validation_humaine=False, journal=journal,
        ),
        creer_outil(
            excel_lire_plage,
            nom="excel_lire_plage",
            description=(
                f"Lit une plage de cellules d'une feuille Excel (ex. A1:F40). "
                f"Renvoie un tableau JSON, limité à {MAX_LIGNES} lignes. "
                "Les formules ne sont pas recalculées (valeurs en cache)."
            ),
            schema=ArgsLirePlage, ecrit=False, validation_humaine=False, journal=journal,
        ),
    ]
    if not allow_write:
        return lecture
    return lecture + [
        creer_outil(
            excel_ecrire_cellules,
            nom="excel_ecrire_cellules",
            description=(
                "Écrit des valeurs dans des cellules d'une feuille existante, "
                'ex. {"F1": "Moyenne", "F2": 14.5}. Renvoie le nombre de cellules écrites.'
            ),
            schema=ArgsEcrireCellules, ecrit=True, validation_humaine=human_review, journal=journal,
        ),
        creer_outil(
            excel_ajouter_feuille,
            nom="excel_ajouter_feuille",
            description="Ajoute une feuille à un classeur existant, avec des en-têtes en ligne 1.",
            schema=ArgsAjouterFeuille, ecrit=True, validation_humaine=human_review, journal=journal,
        ),
        creer_outil(
            excel_creer_classeur,
            nom="excel_creer_classeur",
            description=(
                "Crée un nouveau classeur .xlsx avec ses feuilles et leurs en-têtes. "
                "Refuse d'écraser un fichier existant. Renvoie le chemin créé."
            ),
            schema=ArgsCreerClasseur, ecrit=True, validation_humaine=human_review, journal=journal,
        ),
    ]
