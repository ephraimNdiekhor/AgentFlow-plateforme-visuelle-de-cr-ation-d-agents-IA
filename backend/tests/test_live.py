"""Partie 2 : exécution en arrière-plan + flux SSE en direct, utilisés par le canevas React Flow."""
import json
import time

DEMANDE = ("Calcule la moyenne de chaque étudiant, ajoute une colonne Moyenne, crée resultats.xlsx "
           "avec le classement, puis range les anciens fichiers dans un dossier archives")


def _attendre(client, run_id, delai=30):
    """Attend que l'exécution en arrière-plan quitte l'état "running"."""
    fin = time.time() + delai
    while time.time() < fin:
        run = client.get(f"/runs/{run_id}").json()
        if run["status"] != "running":
            return run
        time.sleep(0.05)
    raise AssertionError("exécution toujours en cours")


def _lire_sse(client, run_id, after=0):
    with client.stream("GET", f"/runs/{run_id}/events", params={"after": after}) as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        return [json.loads(l[6:]) for l in r.iter_lines() if l.startswith("data: ")]


def test_liste_des_workflows(client, wf_demo):
    assert client.get("/workflows").json() == []
    client.post("/workflows", json=wf_demo)
    assert [w["id"] for w in client.get("/workflows").json()] == ["wf-notes"]


def test_scenario_en_arriere_plan(client, wf_demo):
    client.post("/workflows", json=wf_demo)
    run = client.post("/workflows/wf-notes/runs", json={"message": DEMANDE, "background": True}).json()
    assert run["status"] == "running"  # la main est rendue tout de suite
    run_id = run["run_id"]

    pauses, vus = 0, 0
    run = _attendre(client, run_id)
    while run["status"] == "interrupted":
        evs = _lire_sse(client, run_id, after=vus)  # on ne relit que les nouveaux
        assert evs[-1]["type"] == "end" and evs[-1]["status"] == "interrupted"
        assert any(e["type"] == "interrupt" for e in evs)
        vus += len(evs)
        pauses += 1
        r = client.post(f"/runs/{run_id}/decision", json={"approve": True, "background": True})
        assert r.json()["status"] == "running"
        # une 2e décision pendant l'exécution est refusée (ou arrive après une nouvelle pause)
        run = _attendre(client, run_id)
    assert run["status"] == "completed", run
    assert pauses == 5
    tous = _lire_sse(client, run_id)
    assert tous[-1] == {**tous[-1], "type": "end", "status": "completed"}
    assert {"agent", "excel", "fs"} <= {e["node_id"] for e in tous if e["type"] == "node_start"}


def test_decision_pendant_execution_refusee(client, wf_demo):
    client.post("/workflows", json=wf_demo)
    run = client.post("/workflows/wf-notes/runs", json={"message": DEMANDE, "background": True}).json()
    # tant que l'exécution tourne, il n'y a rien à décider
    r = client.post(f"/runs/{run['run_id']}/decision", json={"approve": True})
    assert r.status_code in (409, 200)  # 200 seulement si la pause est déjà atteinte
    _attendre(client, run["run_id"])
