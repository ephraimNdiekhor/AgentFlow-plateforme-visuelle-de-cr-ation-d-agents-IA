"""Rejoue le scénario de démonstration contre l'API, en validant chaque écriture au terminal.

    uvicorn agentflow.api:app --reload          # dans un autre terminal, depuis backend/
    python scripts/run_demo.py                  # avec le modèle du JSON (Gemini par défaut)
    python scripts/run_demo.py --oui            # approuve tout sans demander
    python scripts/run_demo.py --fake --local   # répétition sans réseau ni serveur (modèle simulé)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

DEMANDE = ("Calcule la moyenne de chaque étudiant, ajoute une colonne Moyenne, crée resultats.xlsx "
           "avec le classement, puis range les anciens fichiers dans un dossier archives")


def afficher(events, deja):
    for ev in events[deja:]:
        t = ev["type"]
        if t == "node_start":
            print(f"  ▶ bloc {ev['node_id']}")
        elif t == "tool_call":
            args = json.dumps(ev["args"], ensure_ascii=False)
            print(f"    → {ev['tool']}({args[:160]}{'…' if len(args) > 160 else ''})")
        elif t == "tool_result":
            print(f"    ← {ev['status']}: {ev['content'][:160]}")
        elif t == "message":
            print("\n" + ev["content"])
        elif t == "error":
            print(f"  ✖ {ev['message']}")
    return len(events)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--api", default="http://127.0.0.1:8000")
    p.add_argument("--workflow", default=str(BACKEND / "examples/wf-notes.json"))
    p.add_argument("--message", default=DEMANDE)
    p.add_argument("--oui", action="store_true", help="approuver toutes les écritures")
    p.add_argument("--fake", action="store_true", help="remplacer le modèle par le modèle simulé")
    p.add_argument("--local", action="store_true", help="appeler l'API en mémoire (pas de serveur)")
    a = p.parse_args()

    wf = json.loads(Path(a.workflow).read_text(encoding="utf-8"))
    if a.fake:
        from agentflow import scenario_simule

        agent = next(n for n in wf["nodes"] if n["type"] == "agent")
        agent["data"].update(provider="fake", model=scenario_simule.enregistrer())

    if a.local:
        from fastapi.testclient import TestClient

        from agentflow.api import create_app

        client = TestClient(create_app()).__enter__()
    else:
        import httpx

        client = httpx.Client(base_url=a.api, timeout=300)

    if client.get(f"/workflows/{wf['id']}").status_code == 200:
        r = client.put(f"/workflows/{wf['id']}", json=wf)
    else:
        r = client.post("/workflows", json=wf)
    r.raise_for_status()
    v = client.post(f"/workflows/{wf['id']}/validate").json()
    for i in v["issues"]:
        print(f"[{i['severity']}] {i['node_id']}: {i['message']}")
    if not v["valid"]:
        sys.exit("Workflow invalide.")

    print(f"Utilisateur : {a.message}\n")
    run = client.post(f"/workflows/{wf['id']}/runs", json={"message": a.message}).json()
    vus = afficher(run["events"], 0)
    while run["status"] == "interrupted":
        print("\n  ⏸ Validation demandée :")
        for act in run["pending"]:
            print(f"     - {act['name']} {json.dumps(act['args'], ensure_ascii=False)[:200]}")
        ok = a.oui or input("  Approuver ? [o/N] ").strip().lower() in ("o", "oui", "y")
        run = client.post(f"/runs/{run['run_id']}/decision", json={"approve": ok}).json()
        vus = afficher(run["events"], vus)
    print(f"\nStatut : {run['status']} (run {run['run_id']})")


if __name__ == "__main__":
    main()
