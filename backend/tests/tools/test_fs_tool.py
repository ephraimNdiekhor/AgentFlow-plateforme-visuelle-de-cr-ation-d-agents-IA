"""Tool02 — Système de fichiers."""

import json

import pytest

from agentflow.tools import fabrique_fs
from agentflow.tools.fs_tool import MAX_LECTURE_OCTETS

from .conftest import appeler, outils_par_nom

CONFIG = {"extensions": [".xlsx", ".csv", ".txt"], "allow_write": True,
          "allow_delete": False, "human_review": True}


@pytest.fixture
def fs(espace):
    return fabrique_fs({"root": str(espace), **CONFIG})


def test_droits_et_noms(espace):
    assert set(outils_par_nom(fabrique_fs({"root": str(espace)}))) == {"fs_lister", "fs_lire_texte"}
    assert set(outils_par_nom(fabrique_fs({"root": str(espace), **CONFIG}))) == {
        "fs_lister", "fs_lire_texte", "fs_ecrire_texte", "fs_creer_dossier", "fs_deplacer"}
    complet = outils_par_nom(fabrique_fs({"root": str(espace), **CONFIG, "allow_delete": True}))
    assert "fs_supprimer" in complet
    assert complet["fs_supprimer"].metadata == {"ecrit": True, "validation_humaine": True}
    assert complet["fs_lister"].metadata["ecrit"] is False
    # La suppression exige aussi l'écriture.
    assert "fs_supprimer" not in outils_par_nom(
        fabrique_fs({"root": str(espace), "allow_write": False, "allow_delete": True}))


def test_lister(espace, fs):
    (espace / "image.png").write_bytes(b"x")
    (espace / ".cache").mkdir()
    (espace / "archives").mkdir()
    reponse = json.loads(appeler(fs, "fs_lister"))
    noms = {e["nom"]: e for e in reponse["entrees"]}
    assert set(noms) == {"archives", "lisezmoi.txt", "notes_M2GL.xlsx"}
    assert noms["notes_M2GL.xlsx"]["taille"] > 0 and "modifie" in noms["notes_M2GL.xlsx"]
    assert noms["archives"]["type"] == "dossier"
    assert "1 fichier" in reponse["masques"]


def test_lister_avec_motif(fs):
    reponse = json.loads(appeler(fs, "fs_lister", dossier=".", motif="*.xlsx"))
    assert [e["nom"] for e in reponse["entrees"]] == ["notes_M2GL.xlsx"]


def test_lister_dossier_absent(fs):
    assert "Dossier introuvable" in appeler(fs, "fs_lister", dossier="absent")


def test_lire_texte(fs):
    assert appeler(fs, "fs_lire_texte", fichier="lisezmoi.txt") == "Bonjour M2GL\n"


def test_lire_texte_tronque(espace, fs):
    (espace / "gros.txt").write_text("a" * (MAX_LECTURE_OCTETS * 3), encoding="utf-8")
    texte = appeler(fs, "fs_lire_texte", fichier="gros.txt")
    assert texte.startswith("a" * 100) and "tronqué" in texte
    assert len(texte) < MAX_LECTURE_OCTETS + 100


@pytest.mark.parametrize("fichier, attendu", [
    ("notes_M2GL.xlsx", "Tool01"),
    ("absent.txt", "introuvable"),
    ("script.py", "Extension non autorisée"),
])
def test_lire_texte_refus(espace, fs, fichier, attendu):
    (espace / "script.py").write_text("print()")
    resultat = appeler(fs, "fs_lire_texte", fichier=fichier)
    assert resultat.startswith("Erreur") and attendu in resultat


def test_ecrire_texte(espace, fs):
    assert "créé" in appeler(fs, "fs_ecrire_texte", fichier="resume.txt", contenu="Résumé\n")
    assert (espace / "resume.txt").read_text(encoding="utf-8") == "Résumé\n"
    assert "remplacé" in appeler(fs, "fs_ecrire_texte", fichier="resume.txt", contenu="v2")
    assert (espace / "resume.txt").read_text(encoding="utf-8") == "v2"


@pytest.mark.parametrize("fichier, attendu", [
    ("notes_M2GL.xlsx", "binaire"),
    ("script.sh", "Extension non autorisée"),
    ("absent/x.txt", "parent introuvable"),
])
def test_ecrire_texte_refus(espace, fs, fichier, attendu):
    avant = (espace / "notes_M2GL.xlsx").read_bytes()
    resultat = appeler(fs, "fs_ecrire_texte", fichier=fichier, contenu="x")
    assert resultat.startswith("Erreur") and attendu in resultat
    assert (espace / "notes_M2GL.xlsx").read_bytes() == avant
    assert not (espace / "script.sh").exists()


def test_ecrire_texte_trop_long(fs):
    assert "trop long" in appeler(fs, "fs_ecrire_texte", fichier="g.txt", contenu="a" * (2 * 1024 * 1024))


def test_creer_dossier(espace, fs):
    assert "créé" in appeler(fs, "fs_creer_dossier", dossier="archives/2026")
    assert (espace / "archives" / "2026").is_dir()
    assert "existe déjà" in appeler(fs, "fs_creer_dossier", dossier="archives")
    assert "Un fichier" in appeler(fs, "fs_creer_dossier", dossier="lisezmoi.txt")


def test_deplacer_dans_un_dossier(espace, fs):
    appeler(fs, "fs_creer_dossier", dossier="archives")
    resultat = appeler(fs, "fs_deplacer", source="notes_M2GL.xlsx", destination="archives")
    assert resultat == "Déplacé : notes_M2GL.xlsx → archives/notes_M2GL.xlsx"
    assert (espace / "archives" / "notes_M2GL.xlsx").is_file()
    assert not (espace / "notes_M2GL.xlsx").exists()


def test_deplacer_renommer(espace, fs):
    appeler(fs, "fs_deplacer", source="lisezmoi.txt", destination="lisez-moi.txt")
    assert (espace / "lisez-moi.txt").exists()


@pytest.mark.parametrize("source, destination, attendu", [
    ("absent.txt", "archives", "Source introuvable"),
    ("lisezmoi.txt", "notes_M2GL.xlsx", "existe déjà"),
    ("lisezmoi.txt", "lisezmoi.sh", "Extension non autorisée"),
    ("lisezmoi.txt", "absent/lisezmoi.txt", "introuvable"),
    (".", "archives", "racine"),
    ("archives", "archives/sous", "lui-même"),
])
def test_deplacer_refus(espace, fs, source, destination, attendu):
    (espace / "archives").mkdir()
    resultat = appeler(fs, "fs_deplacer", source=source, destination=destination)
    assert resultat.startswith("Erreur") and attendu in resultat, resultat
    assert (espace / "lisezmoi.txt").exists()


def test_supprimer(espace):
    fs = fabrique_fs({"root": str(espace), **CONFIG, "allow_delete": True})
    assert "supprimé" in appeler(fs, "fs_supprimer", fichier="lisezmoi.txt")
    assert not (espace / "lisezmoi.txt").exists()
    (espace / "archives").mkdir()
    assert appeler(fs, "fs_supprimer", fichier="archives").startswith("Erreur")
    assert (espace / "archives").is_dir()


def test_extensions_sans_point_et_majuscules(espace):
    fs = fabrique_fs({"root": str(espace), "extensions": ["TXT"]})
    assert appeler(fs, "fs_lire_texte", fichier="lisezmoi.txt") == "Bonjour M2GL\n"
