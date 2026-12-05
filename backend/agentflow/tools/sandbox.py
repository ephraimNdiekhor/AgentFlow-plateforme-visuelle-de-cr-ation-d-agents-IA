"""Bac à sable commun aux deux outils.

Règles du sujet (section 4) :
- tout chemin est résolu puis vérifié : il doit rester sous le dossier racine ;
- un ``../`` ou un chemin absolu est refusé ;
- liste blanche d'extensions, tailles et nombres de lignes bornés ;
- les erreurs deviennent des messages lisibles par le modèle ;
- chaque appel d'outil est journalisé.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from contextlib import contextmanager
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Callable, Iterable, Iterator, Mapping

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel

journal_defaut = logging.getLogger("agentflow.tools")

Journal = Callable[[dict], None]


class ErreurOutil(Exception):
    """Erreur prévue, dont le message est destiné au modèle."""


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #


def lire_option(config: Any, nom: str, defaut: Any = None) -> Any:
    """Lit une option sur un objet (modèle Pydantic, dataclass) ou un dict."""
    if isinstance(config, Mapping):
        return config.get(nom, defaut)
    return getattr(config, nom, defaut)


def racine_depuis(config: Any) -> Path:
    """Renvoie le dossier racine résolu. Lève ValueError s'il est invalide.

    Erreur levée ici (et non renvoyée en texte) : c'est une erreur de
    configuration du bloc, à signaler au moment de la validation du workflow,
    pas au modèle.
    """
    root = lire_option(config, "root")
    if not root:
        raise ValueError("Dossier racine non renseigné")
    racine = Path(root).expanduser().resolve()
    if not racine.is_dir():
        raise ValueError(f"Dossier racine inexistant : {root}")
    return racine


def normaliser_extensions(extensions: Iterable[str] | None) -> frozenset[str]:
    if not extensions:
        return frozenset()
    return frozenset(
        (e if e.startswith(".") else f".{e}").lower() for e in extensions if e
    )


# --------------------------------------------------------------------------- #
# Résolution des chemins
# --------------------------------------------------------------------------- #


def chemin_sur(racine: Path, relatif: str) -> Path:
    """Résout ``relatif`` sous ``racine`` ou lève ErreurOutil.

    Refuse explicitement, avant toute résolution :
    - les chemins vides ou non textuels, les octets nuls ;
    - les chemins absolus (POSIX ``/x``, Windows ``C:\\x`` ou ``\\\\serveur``) ;
    - tout segment ``..``, même si le chemin final retomberait dans la racine.
    Puis vérifie après ``resolve()`` (qui suit les liens symboliques) que la
    cible reste sous la racine : un lien qui pointe dehors est refusé.
    """
    if not isinstance(relatif, str) or not relatif.strip():
        raise ErreurOutil("Chemin vide")
    if "\x00" in relatif:
        raise ErreurOutil(f"Chemin invalide : {relatif!r}")
    texte = relatif.strip()
    if (
        PurePosixPath(texte).is_absolute()
        or PureWindowsPath(texte).is_absolute()
        or PureWindowsPath(texte).drive
        or texte.startswith(("/", "\\", "~"))
    ):
        raise ErreurOutil(f"Chemin absolu refusé : {relatif}")
    segments = texte.replace("\\", "/").split("/")
    if ".." in segments:
        raise ErreurOutil(f"Chemin hors du dossier autorisé : {relatif}")

    racine = racine.resolve()
    cible = (racine / texte).resolve()
    if not cible.is_relative_to(racine):
        raise ErreurOutil(f"Chemin hors du dossier autorisé : {relatif}")
    return cible


def relatif_a(racine: Path, chemin: Path) -> str:
    """Chemin affiché au modèle : toujours relatif à la racine, jamais absolu."""
    rel = chemin.resolve().relative_to(racine.resolve()).as_posix()
    return rel or "."


def verifier_extension(chemin: Path, autorisees: frozenset[str], relatif: str) -> None:
    if chemin.suffix.lower() not in autorisees:
        liste = ", ".join(sorted(autorisees)) or "aucune"
        raise ErreurOutil(
            f"Extension non autorisée : {relatif} (autorisées : {liste})"
        )


# --------------------------------------------------------------------------- #
# Verrous par fichier
# --------------------------------------------------------------------------- #

_verrous: dict[Path, threading.Lock] = {}
_verrou_registre = threading.Lock()


@contextmanager
def verrou_fichiers(*chemins: Path) -> Iterator[None]:
    """Sérialise les lectures-modifications-écritures sur les mêmes fichiers.

    ToolNode peut exécuter plusieurs appels d'un même tour en parallèle (threads) :
    sans verrou, deux écritures sur un même classeur se perdent. Les verrous sont
    pris dans un ordre stable pour éviter les interblocages. Portée : un processus.
    """
    cles = sorted({c.resolve() for c in chemins}, key=str)
    with _verrou_registre:
        verrous = [_verrous.setdefault(c, threading.Lock()) for c in cles]
    for v in verrous:
        v.acquire()
    try:
        yield
    finally:
        for v in reversed(verrous):
            v.release()


def fichier_temporaire(chemin: Path) -> Path:
    """Nom temporaire unique, caché, dans le même dossier (pour os.replace)."""
    return chemin.with_name(f".~{chemin.stem}.{threading.get_ident()}.{time.monotonic_ns()}.tmp{chemin.suffix}")


# --------------------------------------------------------------------------- #
# Fabrication des outils LangChain
# --------------------------------------------------------------------------- #


def _resume(valeur: Any, limite: int = 500) -> str:
    texte = valeur if isinstance(valeur, str) else json.dumps(valeur, default=str, ensure_ascii=False)
    return texte if len(texte) <= limite else texte[:limite] + "…"


def creer_outil(
    fonction: Callable[..., str],
    *,
    nom: str,
    description: str,
    schema: type[BaseModel],
    ecrit: bool,
    validation_humaine: bool,
    journal: Journal | None,
) -> BaseTool:
    """Enveloppe ``fonction`` : erreurs en texte, journalisation, métadonnées."""

    def executer(**arguments: Any) -> str:
        debut = time.perf_counter()
        statut = "ok"
        try:
            resultat = fonction(**arguments)
        except ErreurOutil as erreur:
            statut = "erreur"
            resultat = f"Erreur : {erreur}"
        except Exception as erreur:  # jamais d'exception qui arrête l'agent
            statut = "erreur"
            resultat = f"Erreur : {type(erreur).__name__} : {erreur}"
        entree = {
            "fonction": nom,
            "arguments": arguments,
            "duree_ms": round((time.perf_counter() - debut) * 1000, 2),
            "statut": statut,
            "resultat": _resume(resultat),
        }
        if journal is not None:
            try:
                journal(entree)
            except Exception:  # un journal défaillant ne casse pas l'outil
                journal_defaut.exception("Échec du journal pour %s", nom)
        else:
            journal_defaut.info("%s", json.dumps(entree, default=str, ensure_ascii=False))
        return resultat

    return StructuredTool.from_function(
        func=executer,
        name=nom,
        description=description,
        args_schema=schema,
        metadata={"ecrit": ecrit, "validation_humaine": bool(ecrit and validation_humaine)},
    )
