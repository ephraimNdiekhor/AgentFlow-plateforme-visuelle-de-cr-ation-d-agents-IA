import shutil
from pathlib import Path

import pytest

NOTES = Path(__file__).parent / "donnees" / "notes_M2GL.xlsx"
MATIERES = [
    "Agents IA",
    "Génie logiciel avancé",
    "Architecture logicielle",
    "Bases de données avancées",
    "Gestion de projet",
]


@pytest.fixture
def espace(tmp_path: Path) -> Path:
    """Dossier de travail neuf avec une copie de notes_M2GL.xlsx."""
    racine = tmp_path / "workspace"
    racine.mkdir()
    shutil.copy(NOTES, racine / "notes_M2GL.xlsx")
    (racine / "lisezmoi.txt").write_text("Bonjour M2GL\n", encoding="utf-8")
    return racine


@pytest.fixture
def secret(tmp_path: Path) -> Path:
    """Fichier hors du bac à sable, que les outils ne doivent jamais atteindre."""
    chemin = tmp_path / "secret.txt"
    chemin.write_text("MOT DE PASSE", encoding="utf-8")
    return chemin


def outils_par_nom(outils):
    return {o.name: o for o in outils}


def appeler(outils, nom_outil, /, **arguments):
    return outils_par_nom(outils)[nom_outil].invoke(arguments)
