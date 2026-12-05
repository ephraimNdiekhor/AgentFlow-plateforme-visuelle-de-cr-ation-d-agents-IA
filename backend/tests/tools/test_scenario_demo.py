"""Scénario imposé, joué à la main avec les outils (sans modèle) :
moyennes, colonne Moyenne, resultats.xlsx avec classement, puis archives."""

import json

from openpyxl import load_workbook

from agentflow.tools import fabrique_excel, fabrique_fs

from .conftest import MATIERES, appeler


def _note(valeur):
    return 0 if valeur == "ABS" else float(valeur)


def test_scenario_de_demonstration(espace):
    excel = fabrique_excel({"root": str(espace), "allow_write": True})
    fs = fabrique_fs({"root": str(espace), "extensions": [".xlsx", ".csv", ".txt"], "allow_write": True})

    infos = json.loads(appeler(excel, "excel_lire_plage", fichier="notes_M2GL.xlsx",
                               feuille="Infos", plage="A5:C9"))["valeurs"]
    coefs = {feuille: coef for _, coef, feuille in infos}
    assert list(coefs) == MATIERES and sum(coefs.values()) == 11

    totaux, etudiants = {}, {}
    for feuille in MATIERES:
        lignes = json.loads(appeler(excel, "excel_lire_plage", fichier="notes_M2GL.xlsx",
                                    feuille=feuille, plage="A2:E26"))["valeurs"]
        assert len(lignes) == 25
        cellules = {"F1": "Moyenne"}
        for i, (matricule, prenom, nom, cc, examen) in enumerate(lignes, start=2):
            module = round(0.4 * _note(cc) + 0.6 * _note(examen), 2)
            cellules[f"F{i}"] = module
            totaux[matricule] = totaux.get(matricule, 0) + coefs[feuille] * module
            etudiants[matricule] = (prenom, nom)
        assert appeler(excel, "excel_ecrire_cellules", fichier="notes_M2GL.xlsx",
                       feuille=feuille, cellules=cellules).startswith("26 cellule(s)")

    moyennes = {m: round(t / 11, 2) for m, t in totaux.items()}
    classement = sorted(moyennes.items(), key=lambda x: -x[1])

    assert appeler(excel, "excel_creer_classeur", fichier="resultats.xlsx",
                   feuilles={"Classement": ["Rang", "Matricule", "Prénom", "Nom", "Moyenne"]}) == "resultats.xlsx"
    cellules = {}
    for rang, (matricule, moyenne) in enumerate(classement, start=1):
        ligne = rang + 1
        prenom, nom = etudiants[matricule]
        cellules.update({f"A{ligne}": rang, f"B{ligne}": matricule, f"C{ligne}": prenom,
                         f"D{ligne}": nom, f"E{ligne}": moyenne})
    appeler(excel, "excel_ecrire_cellules", fichier="resultats.xlsx", feuille="Classement", cellules=cellules)

    assert "créé" in appeler(fs, "fs_creer_dossier", dossier="archives")
    assert "Déplacé" in appeler(fs, "fs_deplacer", source="notes_M2GL.xlsx", destination="archives")

    # Vérifications finales
    awa = load_workbook(espace / "archives" / "notes_M2GL.xlsx")["Agents IA"]
    assert awa["F1"].value == "Moyenne" and awa["F2"].value == round(0.4 * 13 + 0.6 * 14.5, 2)
    ws = load_workbook(espace / "resultats.xlsx")["Classement"]
    assert ws.max_row == 26
    valeurs = [ws[f"E{i}"].value for i in range(2, 27)]
    assert valeurs == sorted(valeurs, reverse=True)
    noms = {e["nom"] for e in json.loads(appeler(fs, "fs_lister"))["entrees"]}
    assert noms == {"archives", "lisezmoi.txt", "resultats.xlsx"}
