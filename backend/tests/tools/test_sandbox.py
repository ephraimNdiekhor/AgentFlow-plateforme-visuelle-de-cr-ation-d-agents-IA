"""Tentatives de sortie du bac à sable, sur chemin_sur et sur chaque outil."""

import os
import sys

import pytest

from agentflow.tools import fabrique_excel, fabrique_fs
from agentflow.tools.sandbox import ErreurOutil, chemin_sur, racine_depuis

from .conftest import appeler, outils_par_nom

EVASIONS = [
    "../secret.txt",
    "../../etc/passwd",
    "sous/../../secret.txt",
    "./../secret.txt",
    "..\\secret.txt",
    "/etc/passwd",
    "\\\\serveur\\partage\\x.txt",
    "C:\\Windows\\win.ini",
    "C:secret.txt",
    "~/secret.txt",
    "notes\x00.txt",
    "",
    "   ",
]


@pytest.mark.parametrize("chemin", EVASIONS)
def test_chemin_sur_refuse_les_evasions(espace, chemin):
    with pytest.raises(ErreurOutil):
        chemin_sur(espace, chemin)


def test_chemin_sur_refuse_le_chemin_absolu_de_la_racine_elle_meme(espace):
    with pytest.raises(ErreurOutil, match="absolu"):
        chemin_sur(espace, str(espace / "notes_M2GL.xlsx"))


def test_chemin_sur_accepte_un_chemin_interne(espace):
    assert chemin_sur(espace, "notes_M2GL.xlsx") == (espace / "notes_M2GL.xlsx").resolve()
    assert chemin_sur(espace, "./archives/x.txt") == (espace / "archives" / "x.txt").resolve()


def test_chemin_sur_refuse_les_points_meme_s_ils_retombent_dedans(espace):
    # Hypothèse : tout segment « .. » est refusé, même inoffensif.
    with pytest.raises(ErreurOutil):
        chemin_sur(espace, "archives/../notes_M2GL.xlsx")


@pytest.mark.skipif(sys.platform == "win32", reason="liens symboliques")
def test_lien_symbolique_vers_l_exterieur_refuse(espace, secret):
    os.symlink(secret, espace / "raccourci.txt")
    os.symlink(secret.parent, espace / "dossier_lien")
    with pytest.raises(ErreurOutil):
        chemin_sur(espace, "raccourci.txt")
    with pytest.raises(ErreurOutil):
        chemin_sur(espace, "dossier_lien/secret.txt")


def test_racine_inexistante_refusee_a_la_fabrique(tmp_path):
    with pytest.raises(ValueError, match="inexistant"):
        racine_depuis({"root": str(tmp_path / "absent")})
    with pytest.raises(ValueError):
        fabrique_fs({"root": ""})
    with pytest.raises(ValueError):
        fabrique_excel({"root": str(tmp_path / "absent")})


# --- Toutes les fonctions, toutes les évasions : un message, jamais d'exception ---

EVASIONS_OUTILS = ["../secret.txt", "/etc/passwd", "sous/../../secret.txt", "..\\secret.txt"]


def _tous_les_outils(espace):
    excel = fabrique_excel({"root": str(espace), "allow_write": True})
    fs = fabrique_fs({"root": str(espace), "extensions": [".txt", ".xlsx"],
                      "allow_write": True, "allow_delete": True})
    return outils_par_nom(excel + fs)


def _arguments(nom, chemin):
    return {
        "excel_lister_feuilles": {"fichier": chemin},
        "excel_lire_plage": {"fichier": chemin, "feuille": "Infos", "plage": "A1:B2"},
        "excel_ecrire_cellules": {"fichier": chemin, "feuille": "Infos", "cellules": {"A1": 1}},
        "excel_ajouter_feuille": {"fichier": chemin, "nom": "X", "en_tetes": []},
        "excel_creer_classeur": {"fichier": chemin, "feuilles": {"A": []}},
        "fs_lister": {"dossier": chemin, "motif": "*"},
        "fs_lire_texte": {"fichier": chemin},
        "fs_ecrire_texte": {"fichier": chemin, "contenu": "pirate"},
        "fs_creer_dossier": {"dossier": chemin},
        "fs_deplacer": {"source": "lisezmoi.txt", "destination": chemin},
        "fs_supprimer": {"fichier": chemin},
    }[nom]


NOMS = [
    "excel_lister_feuilles", "excel_lire_plage", "excel_ecrire_cellules",
    "excel_ajouter_feuille", "excel_creer_classeur", "fs_lister", "fs_lire_texte",
    "fs_ecrire_texte", "fs_creer_dossier", "fs_deplacer", "fs_supprimer",
]


@pytest.mark.parametrize("nom", NOMS)
@pytest.mark.parametrize("chemin", EVASIONS_OUTILS)
def test_aucun_outil_ne_sort_du_bac_a_sable(espace, secret, nom, chemin):
    avant = sorted(p.name for p in secret.parent.iterdir())
    resultat = _tous_les_outils(espace)[nom].invoke(_arguments(nom, chemin))
    assert isinstance(resultat, str)
    assert resultat.startswith("Erreur"), resultat
    assert "MOT DE PASSE" not in resultat
    assert secret.read_text(encoding="utf-8") == "MOT DE PASSE"
    assert sorted(p.name for p in secret.parent.iterdir()) == avant
    assert (espace / "lisezmoi.txt").exists()


def test_deplacer_depuis_l_exterieur_refuse(espace, secret):
    fs = fabrique_fs({"root": str(espace), "extensions": [".txt"], "allow_write": True})
    assert appeler(fs, "fs_deplacer", source="../secret.txt", destination="vole.txt").startswith("Erreur")
    assert secret.exists() and not (espace / "vole.txt").exists()


def test_lister_un_motif_qui_remonte_est_refuse(espace):
    fs = fabrique_fs({"root": str(espace)})
    assert appeler(fs, "fs_lister", dossier=".", motif="../*").startswith("Erreur")


@pytest.mark.skipif(sys.platform == "win32", reason="liens symboliques")
def test_lister_masque_les_liens_vers_l_exterieur(espace, secret):
    os.symlink(secret, espace / "raccourci.txt")
    fs = fabrique_fs({"root": str(espace), "extensions": [".txt"]})
    assert "raccourci" not in appeler(fs, "fs_lister")
    assert appeler(fs, "fs_lire_texte", fichier="raccourci.txt").startswith("Erreur")


def test_les_messages_ne_divulguent_pas_le_chemin_absolu(espace):
    fs = fabrique_fs({"root": str(espace), "allow_write": True})
    for resultat in (
        appeler(fs, "fs_lister"),
        appeler(fs, "fs_creer_dossier", dossier="archives"),
        appeler(fs, "fs_deplacer", source="lisezmoi.txt", destination="archives"),
    ):
        assert str(espace) not in resultat
