"""Tool02 — Système de fichiers.

La fabrique reçoit la configuration du bloc et renvoie des outils LangChain liés
à son dossier racine. Le modèle ne choisit jamais la racine.
"""

from __future__ import annotations

import fnmatch
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field

from agentflow.tools.sandbox import (
    ErreurOutil,
    Journal,
    chemin_sur,
    creer_outil,
    fichier_temporaire,
    lire_option,
    normaliser_extensions,
    racine_depuis,
    relatif_a,
    verifier_extension,
    verrou_fichiers,
)

# Hypothèses (à confirmer par le groupe) : liste par défaut si le bloc n'en donne
# pas, 200 entrées au plus par listage, 1 Mo au plus par écriture, et refus
# d'écrire du texte dans un format binaire (.xlsx…) pour ne pas le corrompre.
EXTENSIONS_DEFAUT = (".txt", ".csv", ".md", ".json", ".xlsx")
EXTENSIONS_BINAIRES = frozenset({".xlsx", ".xlsm", ".xls", ".docx", ".pdf", ".zip", ".png", ".jpg"})
MAX_LECTURE_OCTETS = 20 * 1024
MAX_ECRITURE_OCTETS = 1024 * 1024
MAX_ENTREES = 200


class ArgsLister(BaseModel):
    dossier: str = Field(default=".", description="Dossier relatif au dossier de travail ('.' pour la racine)")
    motif: str = Field(default="*", description="Filtre sur le nom, ex. *.xlsx")


class ArgsLireTexte(BaseModel):
    fichier: str = Field(description="Fichier texte relatif au dossier de travail")


class ArgsEcrireTexte(BaseModel):
    fichier: str = Field(description="Fichier texte relatif au dossier de travail")
    contenu: str = Field(description="Contenu complet du fichier (remplace l'existant)")


class ArgsCreerDossier(BaseModel):
    dossier: str = Field(description="Dossier à créer, relatif au dossier de travail, ex. archives")


class ArgsDeplacer(BaseModel):
    source: str = Field(description="Fichier ou dossier à déplacer, relatif au dossier de travail")
    destination: str = Field(
        description="Nouveau chemin, ou dossier existant dans lequel ranger la source, ex. archives"
    )


class ArgsSupprimer(BaseModel):
    fichier: str = Field(description="Fichier à supprimer, relatif au dossier de travail")


def _horodatage(chemin: Path) -> str:
    return datetime.fromtimestamp(chemin.stat().st_mtime, tz=timezone.utc).isoformat(timespec="seconds")


def fabrique_fs(config: Any, journal: Journal | None = None) -> list[BaseTool]:
    """Renvoie les outils Tool02 liés au dossier racine de ``config``.

    ``config`` : objet ou dict avec ``root``, ``extensions``, ``allow_write``
    (défaut False), ``allow_delete`` (défaut False) et ``human_review`` (défaut True).
    """
    racine = racine_depuis(config)
    extensions = normaliser_extensions(lire_option(config, "extensions") or EXTENSIONS_DEFAUT)
    allow_write = bool(lire_option(config, "allow_write", False))
    allow_delete = bool(lire_option(config, "allow_delete", False))
    human_review = bool(lire_option(config, "human_review", True))

    def _fichier_autorise(relatif: str, doit_exister: bool = True) -> Path:
        chemin = chemin_sur(racine, relatif)
        verifier_extension(chemin, extensions, relatif)
        if doit_exister and not chemin.is_file():
            raise ErreurOutil(f"Fichier introuvable : {relatif}")
        return chemin

    def _dossier(relatif: str) -> Path:
        chemin = racine if relatif.strip() in ("", ".", "./") else chemin_sur(racine, relatif)
        if not chemin.is_dir():
            raise ErreurOutil(f"Dossier introuvable : {relatif}")
        return chemin

    def fs_lister(dossier: str = ".", motif: str = "*") -> str:
        motif = (motif or "*").strip()
        if "/" in motif or "\\" in motif or ".." in motif:
            raise ErreurOutil(f"Motif invalide : {motif} (un nom seul, ex. *.xlsx)")
        base = _dossier(dossier)
        entrees, ignores = [], 0
        for enfant in sorted(base.iterdir(), key=lambda p: p.name.lower()):
            if enfant.name.startswith(".") or not fnmatch.fnmatch(enfant.name, motif):
                continue
            # Un lien qui sort du bac à sable n'est pas montré.
            if not enfant.resolve().is_relative_to(racine):
                continue
            if enfant.is_dir():
                entrees.append({"nom": enfant.name, "type": "dossier", "modifie": _horodatage(enfant)})
            elif enfant.suffix.lower() in extensions:
                entrees.append(
                    {"nom": enfant.name, "type": "fichier", "taille": enfant.stat().st_size,
                     "modifie": _horodatage(enfant)}
                )
            else:
                ignores += 1
        reponse: dict[str, Any] = {"dossier": relatif_a(racine, base), "entrees": entrees[:MAX_ENTREES]}
        if len(entrees) > MAX_ENTREES:
            reponse["tronque"] = f"{len(entrees)} entrées, seules les {MAX_ENTREES} premières sont listées"
        if ignores:
            reponse["masques"] = f"{ignores} fichier(s) d'extension non autorisée"
        return json.dumps(reponse, ensure_ascii=False)

    def fs_lire_texte(fichier: str) -> str:
        chemin = _fichier_autorise(fichier)
        if chemin.suffix.lower() in EXTENSIONS_BINAIRES:
            raise ErreurOutil(f"Fichier binaire : {fichier} (utilisez Tool01 pour les classeurs Excel)")
        with chemin.open("rb") as flux:
            brut = flux.read(MAX_LECTURE_OCTETS + 1)
        tronque = len(brut) > MAX_LECTURE_OCTETS
        texte = brut[:MAX_LECTURE_OCTETS].decode("utf-8", errors="replace")
        texte = texte.replace("\r\n", "\n").replace("\r", "\n")
        if tronque:
            texte += f"\n[… contenu tronqué à {MAX_LECTURE_OCTETS // 1024} Ko]"
        return texte

    def fs_ecrire_texte(fichier: str, contenu: str) -> str:
        chemin = _fichier_autorise(fichier, doit_exister=False)
        if chemin.suffix.lower() in EXTENSIONS_BINAIRES:
            raise ErreurOutil(f"Écriture de texte refusée dans un fichier binaire : {fichier}")
        donnees = contenu.encode("utf-8")
        if len(donnees) > MAX_ECRITURE_OCTETS:
            raise ErreurOutil(f"Contenu trop long (> {MAX_ECRITURE_OCTETS // 1024} Ko)")
        if chemin.is_dir():
            raise ErreurOutil(f"C'est un dossier : {fichier}")
        if not chemin.parent.is_dir():
            raise ErreurOutil(f"Dossier parent introuvable pour {fichier} (créez-le avec fs_creer_dossier)")
        with verrou_fichiers(chemin):
            existait = chemin.exists()
            temporaire = fichier_temporaire(chemin)
            try:
                temporaire.write_bytes(donnees)
                os.replace(temporaire, chemin)
            finally:
                if temporaire.exists():
                    temporaire.unlink()
        verbe = "remplacé" if existait else "créé"
        return f"Fichier {verbe} : {relatif_a(racine, chemin)} ({len(donnees)} octets)"

    def fs_creer_dossier(dossier: str) -> str:
        chemin = chemin_sur(racine, dossier)
        if chemin.is_dir():
            return f"Le dossier existe déjà : {relatif_a(racine, chemin)}"
        if chemin.exists():
            raise ErreurOutil(f"Un fichier porte déjà ce nom : {dossier}")
        chemin.mkdir(parents=True)
        return f"Dossier créé : {relatif_a(racine, chemin)}"

    def fs_deplacer(source: str, destination: str) -> str:
        src = chemin_sur(racine, source)
        if not src.exists():
            raise ErreurOutil(f"Source introuvable : {source}")
        if src == racine:
            raise ErreurOutil("Impossible de déplacer le dossier racine")
        if src.is_file():
            verifier_extension(src, extensions, source)
        dst = chemin_sur(racine, destination)
        if dst.is_dir():
            dst = dst / src.name
        if dst.exists():
            raise ErreurOutil(f"La destination existe déjà : {relatif_a(racine, dst)} (pas d'écrasement)")
        if src.is_file():
            verifier_extension(dst, extensions, destination)
        if src.is_dir() and dst.is_relative_to(src):
            raise ErreurOutil("Impossible de déplacer un dossier dans lui-même")
        if not dst.parent.is_dir():
            raise ErreurOutil(f"Dossier de destination introuvable : {relatif_a(racine, dst.parent)}")
        ancien = relatif_a(racine, src)
        with verrou_fichiers(src, dst):
            if not src.exists():
                raise ErreurOutil(f"Source introuvable : {source}")
            if dst.exists():
                raise ErreurOutil(f"La destination existe déjà : {relatif_a(racine, dst)} (pas d'écrasement)")
            shutil.move(str(src), str(dst))
        return f"Déplacé : {ancien} → {relatif_a(racine, dst)}"

    def fs_supprimer(fichier: str) -> str:
        chemin = _fichier_autorise(fichier)
        chemin.unlink()
        return f"Fichier supprimé : {fichier}"

    outils = [
        creer_outil(
            fs_lister, nom="fs_lister",
            description="Liste un dossier du dossier de travail : noms, tailles, dates. Motif optionnel, ex. *.xlsx.",
            schema=ArgsLister, ecrit=False, validation_humaine=False, journal=journal,
        ),
        creer_outil(
            fs_lire_texte, nom="fs_lire_texte",
            description=f"Lit un fichier texte (limité à {MAX_LECTURE_OCTETS // 1024} Ko).",
            schema=ArgsLireTexte, ecrit=False, validation_humaine=False, journal=journal,
        ),
    ]
    if allow_write:
        outils += [
            creer_outil(
                fs_ecrire_texte, nom="fs_ecrire_texte",
                description="Crée ou remplace un fichier texte avec le contenu donné.",
                schema=ArgsEcrireTexte, ecrit=True, validation_humaine=human_review, journal=journal,
            ),
            creer_outil(
                fs_creer_dossier, nom="fs_creer_dossier",
                description="Crée un dossier (et ses parents) dans le dossier de travail.",
                schema=ArgsCreerDossier, ecrit=True, validation_humaine=human_review, journal=journal,
            ),
            creer_outil(
                fs_deplacer, nom="fs_deplacer",
                description=(
                    "Déplace ou renomme un fichier ou un dossier. Si la destination est un dossier "
                    "existant, la source y est rangée. N'écrase jamais."
                ),
                schema=ArgsDeplacer, ecrit=True, validation_humaine=human_review, journal=journal,
            ),
        ]
    if allow_write and allow_delete:
        outils.append(
            creer_outil(
                fs_supprimer, nom="fs_supprimer",
                description="Supprime un fichier (pas un dossier).",
                schema=ArgsSupprimer, ecrit=True, validation_humaine=human_review, journal=journal,
            )
        )
    return outils
