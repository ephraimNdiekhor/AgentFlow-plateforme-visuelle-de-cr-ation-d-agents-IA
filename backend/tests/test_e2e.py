"""Test de bout en bout : scénario de démo imposé, via l'API, avec un modèle simulé (sans réseau).

« Calcule la moyenne de chaque étudiant, ajoute une colonne Moyenne, crée resultats.xlsx avec le
classement, puis range les anciens fichiers dans un dossier archives. »
"""
from openpyxl import load_workbook

DEMANDE = ("Calcule la moyenne de chaque étudiant, ajoute une colonne Moyenne, crée resultats.xlsx "
           "avec le classement, puis range les anciens fichiers dans un dossier archives")


def _attendu(base):
    """Calcul de référence, indépendant du modèle simulé."""
    wb = load_workbook(base / "workspace/data/notes_M2GL.xlsx", data_only=True)
    coefs = {r[2]: r[1] for r in wb["Infos"].iter_rows(min_row=5, values_only=True) if r[1]}
    moy_matiere, generale = {}, {}
    for feuille, coef in coefs.items():
        moy_matiere[feuille] = []
        for mat, _, _, cc, ex in wb[feuille].iter_rows(min_row=2, max_col=5, values_only=True):
            note = lambda v: v if isinstance(v, (int, float)) else 0  # ABS = 0
            m = round(0.4 * note(cc) + 0.6 * note(ex), 2)
            moy_matiere[feuille].append(m)
            generale[mat] = generale.get(mat, 0) + m * coef
    total = sum(coefs.values())
    return moy_matiere, {k: round(v / total, 2) for k, v in generale.items()}


def test_scenario_de_demo(client, base, wf_demo):
    moy_matiere, generale = _attendu(base)

    r = client.post("/workflows", json=wf_demo)
    assert r.status_code == 201, r.text
    assert client.post("/workflows/wf-notes/validate").json()["valid"] is True

    run = client.post("/workflows/wf-notes/runs", json={"message": DEMANDE}).json()
    run_id = run["run_id"]

    # L'agent se met en pause avant chaque écriture ; on approuve à chaque fois.
    validations = []
    while run["status"] == "interrupted":
        validations.append([a["name"] for a in run["pending"]])
        run = client.post(f"/runs/{run_id}/decision", json={"approve": True}).json()
    assert run["status"] == "completed", run

    assert validations == [
        ["excel_ecrire_cellules"] * 5,
        ["excel_creer_classeur"],
        ["excel_ecrire_cellules"],
        ["fs_creer_dossier"],
        ["fs_deplacer"],
    ]

    # Aucun appel d'outil n'a échoué
    erreurs = [e for e in run["events"] if e["type"] == "tool_result" and
               (e["status"] == "error" or e["content"].startswith("Erreur"))]
    assert erreurs == [], [e["content"] for e in erreurs]

    # Les deux outils ont été enchaînés et les blocs du canevas se sont allumés
    allumes = {e["node_id"] for e in run["events"] if e["type"] == "node_start"}
    assert {"agent", "excel", "fs"} <= allumes

    # 1) colonne Moyenne dans chaque feuille matière (fichier désormais archivé)
    archive = base / "workspace/archives/notes_M2GL.xlsx"
    assert archive.exists() and not (base / "workspace/data/notes_M2GL.xlsx").exists()
    wb = load_workbook(archive)
    for feuille, moys in moy_matiere.items():
        ws = wb[feuille]
        assert ws["F1"].value == "Moyenne"
        assert [ws[f"F{i}"].value for i in range(2, 27)] == moys

    # 2) resultats.xlsx avec le classement
    ws = load_workbook(base / "workspace/data/resultats.xlsx")["Classement"]
    lignes = list(ws.iter_rows(values_only=True))
    assert lignes[0] == ("Rang", "Matricule", "Prénom", "Nom", "Moyenne générale")
    corps = lignes[1:]
    assert len(corps) == 25
    assert {l[1]: l[4] for l in corps} == generale
    assert [l[4] for l in corps] == sorted(generale.values(), reverse=True)
    assert corps[0][0] == 1

    # 3) résumé final
    assert "archives/notes_M2GL.xlsx" in run["output"] and "resultats.xlsx" in run["output"]
    assert run["events"][-1] == {**run["events"][-1], "type": "end", "status": "completed"}

    # Journal des appels d'outils et historique
    journal = client.get(f"/runs/{run_id}/tool-calls").json()
    assert {j["fonction"] for j in journal} >= {"excel_lire_plage", "excel_ecrire_cellules", "fs_deplacer"}
    hist = client.get("/workflows/wf-notes/runs").json()
    assert hist[0]["run_id"] == run_id and hist[0]["status"] == "completed"
    sse = client.get(f"/runs/{run_id}/events").text
    assert "event: interrupt" in sse and "event: end" in sse


def test_scenario_refus_de_l_archivage(client, base, wf_demo):
    client.post("/workflows", json=wf_demo)
    run = client.post("/workflows/wf-notes/runs", json={"message": DEMANDE}).json()
    while run["status"] == "interrupted":
        refuse = run["pending"][0]["name"] == "fs_deplacer"
        run = client.post(f"/runs/{run['run_id']}/decision", json={"approve": not refuse}).json()
    assert run["status"] == "completed"
    assert (base / "workspace/data/notes_M2GL.xlsx").exists()          # pas déplacé
    assert not (base / "workspace/archives/notes_M2GL.xlsx").exists()
    assert "refusée" in run["output"]


def test_api_erreurs(client, wf_demo):
    assert client.post("/workflows/inconnu/runs", json={"message": "x"}).status_code == 404
    client.post("/workflows", json=wf_demo)
    assert client.post("/workflows", json=wf_demo).status_code == 409
    mauvais = {**wf_demo, "id": "wf-bad", "nodes": [{"id": "a", "type": "inconnu"}]}
    assert client.post("/workflows", json=mauvais).status_code == 422
    casse = {**wf_demo, "id": "wf-casse"}
    casse["nodes"] = [dict(n, data={**n["data"], "root": "absent"}) if n["id"] == "excel" else n for n in casse["nodes"]]
    client.post("/workflows", json=casse)
    v = client.post("/workflows/wf-casse/validate").json()
    assert v["valid"] is False and v["issues"][0]["node_id"] == "excel"
    assert client.post("/workflows/wf-casse/runs", json={"message": "x"}).status_code == 422
    run = client.post("/workflows/wf-notes/runs", json={"message": "x"}).json()
    client.post(f"/runs/{run['run_id']}/decision", json={"approve": False})
    # plus d'action en attente une fois le scénario fini
    while (r := client.get(f"/runs/{run['run_id']}").json())["status"] == "interrupted":
        client.post(f"/runs/{run['run_id']}/decision", json={"approve": False})
    assert client.post(f"/runs/{run['run_id']}/decision", json={"approve": True}).status_code == 409
