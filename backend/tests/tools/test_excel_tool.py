"""Tool01 — Excel, sur notes_M2GL.xlsx."""

import json

import pytest
from openpyxl import Workbook, load_workbook

from agentflow.tools import fabrique_excel
from agentflow.tools.excel_tool import MAX_LIGNES

from .conftest import MATIERES, appeler, outils_par_nom


@pytest.fixture
def excel(espace):
    return fabrique_excel({"root": str(espace), "allow_write": True, "human_review": True})


def test_noms_et_metadonnees(espace):
    lecture = outils_par_nom(fabrique_excel({"root": str(espace)}))
    assert set(lecture) == {"excel_lister_feuilles", "excel_lire_plage"}
    tous = outils_par_nom(fabrique_excel({"root": str(espace), "allow_write": True}))
    assert set(tous) == {
        "excel_lister_feuilles", "excel_lire_plage", "excel_ecrire_cellules",
        "excel_ajouter_feuille", "excel_creer_classeur",
    }
    assert tous["excel_ecrire_cellules"].metadata == {"ecrit": True, "validation_humaine": True}
    assert tous["excel_lire_plage"].metadata["ecrit"] is False
    sans_revue = outils_par_nom(fabrique_excel({"root": str(espace), "allow_write": True, "human_review": False}))
    assert sans_revue["excel_creer_classeur"].metadata["validation_humaine"] is False


def test_config_objet_pydantic(espace):
    from pydantic import BaseModel

    class ExcelToolConfig(BaseModel):
        root: str
        allow_write: bool = False
        human_review: bool = True

    assert len(fabrique_excel(ExcelToolConfig(root=str(espace), allow_write=True))) == 5


def test_lister_feuilles(excel):
    reponse = json.loads(appeler(excel, "excel_lister_feuilles", fichier="notes_M2GL.xlsx"))
    noms = [f["nom"] for f in reponse["feuilles"]]
    assert noms == ["Infos"] + MATIERES
    agents = reponse["feuilles"][1]
    assert agents["dimensions"] == "A1:E26" and agents["lignes"] == 26 and agents["colonnes"] == 5
    assert "data_only" in reponse["note"]


def test_lire_plage(excel):
    reponse = json.loads(appeler(excel, "excel_lire_plage", fichier="notes_M2GL.xlsx",
                                 feuille="Agents IA", plage="A1:E3"))
    assert reponse["valeurs"][0] == ["Matricule", "Prénom", "Nom", "CC (/20)", "Examen (/20)"]
    assert reponse["valeurs"][1] == ["ISI-M2GL-001", "Awa", "Diop", 13, 14.5]
    assert "tronque" not in reponse


def test_lire_plage_contient_les_absences(excel):
    reponse = json.loads(appeler(excel, "excel_lire_plage", fichier="notes_M2GL.xlsx",
                                 feuille="Agents IA", plage="E24"))
    assert reponse["valeurs"] == [["ABS"]]


def test_lire_plage_infos_coefficients(excel):
    reponse = json.loads(appeler(excel, "excel_lire_plage", fichier="notes_M2GL.xlsx",
                                 feuille="Infos", plage="A5:B9"))
    assert [ligne[1] for ligne in reponse["valeurs"]] == [3, 3, 2, 2, 1]


def test_lire_plage_limite_a_500_lignes(espace, excel):
    classeur = Workbook()
    ws = classeur.active
    ws.title = "Grand"
    for i in range(1, 801):
        ws.cell(row=i, column=1, value=i)
    classeur.save(espace / "grand.xlsx")
    reponse = json.loads(appeler(excel, "excel_lire_plage", fichier="grand.xlsx",
                                 feuille="Grand", plage="A1:A800"))
    assert len(reponse["valeurs"]) == MAX_LIGNES
    assert reponse["valeurs"][-1] == [MAX_LIGNES]
    assert "tronque" in reponse


def test_formules_lues_en_cache(espace, excel):
    classeur = Workbook()
    classeur.active["A1"] = 2
    classeur.active["A2"] = "=A1*2"
    classeur.save(espace / "formules.xlsx")
    reponse = json.loads(appeler(excel, "excel_lire_plage", fichier="formules.xlsx",
                                 feuille="Sheet", plage="A1:A2"))
    # Jamais recalculé par Excel : pas de valeur en cache, et la note le dit.
    assert reponse["valeurs"] == [[2], [None]]
    assert "ne calcule pas" in reponse["note"]


@pytest.mark.parametrize("arguments, attendu", [
    ({"fichier": "notes_M2GL.xlsx", "feuille": "Maths2", "plage": "A1:B2"}, "Feuille inconnue : Maths2"),
    ({"fichier": "absent.xlsx", "feuille": "Infos", "plage": "A1"}, "Fichier introuvable"),
    ({"fichier": "notes_M2GL.xlsx", "feuille": "Infos", "plage": "pas-une-plage"}, "Plage invalide"),
    ({"fichier": "lisezmoi.txt", "feuille": "Infos", "plage": "A1"}, "Extension non autorisée"),
])
def test_erreurs_lisibles(excel, arguments, attendu):
    resultat = appeler(excel, "excel_lire_plage", **arguments)
    assert resultat.startswith("Erreur") and attendu in resultat


def test_fichier_corrompu_donne_un_message(espace, excel):
    (espace / "casse.xlsx").write_bytes(b"pas un zip")
    assert appeler(excel, "excel_lister_feuilles", fichier="casse.xlsx").startswith("Erreur")


def test_ecrire_cellules(espace, excel):
    resultat = appeler(excel, "excel_ecrire_cellules", fichier="notes_M2GL.xlsx", feuille="Agents IA",
                       cellules={"F1": "Moyenne", "F2": 13.9, "f3": 9.8})
    assert resultat.startswith("3 cellule(s)")
    ws = load_workbook(espace / "notes_M2GL.xlsx")["Agents IA"]
    assert (ws["F1"].value, ws["F2"].value, ws["F3"].value) == ("Moyenne", 13.9, 9.8)
    assert ws["A2"].value == "ISI-M2GL-001"  # le reste est intact
    assert not list(espace.glob(".~*"))  # pas de fichier temporaire oublié


@pytest.mark.parametrize("cellules, attendu", [
    ({"F2": "=SUM(D2:E2)"}, "Formule refusée"),
    ({"ZZZZ0": 1}, "Cellule invalide"),
    ({"pas une cellule": 1}, "Cellule invalide"),
    ({}, "Aucune cellule"),
])
def test_ecrire_cellules_refus(espace, excel, cellules, attendu):
    avant = (espace / "notes_M2GL.xlsx").read_bytes()
    resultat = appeler(excel, "excel_ecrire_cellules", fichier="notes_M2GL.xlsx",
                       feuille="Agents IA", cellules=cellules)
    assert resultat.startswith("Erreur") and attendu in resultat
    assert (espace / "notes_M2GL.xlsx").read_bytes() == avant


def test_ecrire_ne_cree_pas_de_fichier(espace, excel):
    resultat = appeler(excel, "excel_ecrire_cellules", fichier="nouveau.xlsx", feuille="A", cellules={"A1": 1})
    assert "introuvable" in resultat and not (espace / "nouveau.xlsx").exists()


def test_ecrire_conserve_les_formules_existantes(espace, excel):
    classeur = Workbook()
    classeur.active["A1"] = 2
    classeur.active["A2"] = "=A1*2"
    classeur.save(espace / "formules.xlsx")
    appeler(excel, "excel_ecrire_cellules", fichier="formules.xlsx", feuille="Sheet", cellules={"B1": "x"})
    assert load_workbook(espace / "formules.xlsx")["Sheet"]["A2"].value == "=A1*2"


def test_ajouter_feuille(espace, excel):
    resultat = appeler(excel, "excel_ajouter_feuille", fichier="notes_M2GL.xlsx", nom="Synthèse",
                       en_tetes=["Matricule", "Moyenne"])
    assert "ajoutée" in resultat
    classeur = load_workbook(espace / "notes_M2GL.xlsx")
    assert classeur.sheetnames[-1] == "Synthèse"
    assert classeur["Synthèse"]["B1"].value == "Moyenne"


@pytest.mark.parametrize("nom, attendu", [
    ("Agents IA", "existe déjà"),
    ("agents ia", "existe déjà"),
    ("a/b", "invalide"),
    ("x" * 32, "trop long"),
    ("", "vide"),
])
def test_ajouter_feuille_refus(excel, nom, attendu):
    resultat = appeler(excel, "excel_ajouter_feuille", fichier="notes_M2GL.xlsx", nom=nom, en_tetes=[])
    assert resultat.startswith("Erreur") and attendu in resultat


def test_creer_classeur(espace, excel):
    resultat = appeler(excel, "excel_creer_classeur", fichier="sorties/resultats.xlsx",
                       feuilles={"Classement": ["Rang", "Matricule", "Moyenne"], "Stats": []})
    assert resultat == "sorties/resultats.xlsx"
    classeur = load_workbook(espace / "sorties" / "resultats.xlsx")
    assert classeur.sheetnames == ["Classement", "Stats"]
    assert [c.value for c in classeur["Classement"][1]] == ["Rang", "Matricule", "Moyenne"]


@pytest.mark.parametrize("fichier, feuilles, attendu", [
    ("notes_M2GL.xlsx", {"A": []}, "existe déjà"),
    ("resultats.csv", {"A": []}, "Extension non autorisée"),
    ("resultats.xlsx", {}, "au moins une feuille"),
    ("resultats.xlsx", {"A": ["=1+1"]}, "Formule refusée"),
])
def test_creer_classeur_refus(espace, excel, fichier, feuilles, attendu):
    resultat = appeler(excel, "excel_creer_classeur", fichier=fichier, feuilles=feuilles)
    assert resultat.startswith("Erreur") and attendu in resultat
    assert not (espace / "resultats.xlsx").exists()


def test_journal(espace):
    entrees = []
    excel = fabrique_excel({"root": str(espace)}, journal=entrees.append)
    appeler(excel, "excel_lire_plage", fichier="notes_M2GL.xlsx", feuille="Maths2", plage="A1")
    (entree,) = entrees
    assert entree["fonction"] == "excel_lire_plage"
    assert entree["arguments"]["feuille"] == "Maths2"
    assert entree["statut"] == "erreur" and "Maths2" in entree["resultat"]
    assert entree["duree_ms"] >= 0


def test_journal_defaillant_ne_casse_pas_l_outil(espace):
    def journal(_):
        raise RuntimeError("disque plein")

    excel = fabrique_excel({"root": str(espace)}, journal=journal)
    assert "feuilles" in appeler(excel, "excel_lister_feuilles", fichier="notes_M2GL.xlsx")


def test_ecritures_paralleles_sur_le_meme_classeur(espace, excel):
    """ToolNode peut lancer plusieurs appels d'un tour en parallèle : aucune écriture ne doit se perdre."""
    from concurrent.futures import ThreadPoolExecutor

    from .conftest import MATIERES

    def ecrire(feuille):
        return appeler(excel, "excel_ecrire_cellules", fichier="notes_M2GL.xlsx",
                       feuille=feuille, cellules={"F1": "Moyenne", "F2": 10})

    for _ in range(3):
        with ThreadPoolExecutor(max_workers=5) as pool:
            resultats = list(pool.map(ecrire, MATIERES))
        assert all(r.startswith("2 cellule(s)") for r in resultats), resultats
    classeur = load_workbook(espace / "notes_M2GL.xlsx")
    assert all(classeur[f]["F1"].value == "Moyenne" for f in MATIERES)
    assert not list(espace.glob(".~*"))
