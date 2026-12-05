# AgentFlow — back-end (outils, moteur, API)

Le canevas envoie un workflow JSON ; le **compilateur** le valide (Pydantic + règles métier),
instancie les outils reliés à l'Agent (Tool01 Excel, Tool02 fichiers), puis construit un graphe
**LangGraph** avec validation humaine avant chaque écriture. L'API **FastAPI** stocke workflows et
exécutions dans SQLite.

## Installation (Python 3.11+)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q                                   # outils + compilateur + bout en bout (modèle simulé)
```

## Lancer la démo de la Partie 1

```bash
cd backend
mkdir -p workspace/data && cp examples/workspace/data/notes_M2GL.xlsx workspace/data/
export GOOGLE_API_KEY=...            # ou GROQ_API_KEY, ou Ollama local (voir « Modèle »)
uvicorn agentflow.api:app --reload   # http://127.0.0.1:8000/docs
python scripts/run_demo.py           # autre terminal : poste examples/wf-notes.json, lance, demande o/N à chaque écriture
```

Répétition sans clé ni serveur : `python scripts/run_demo.py --fake --local --oui`
(le modèle simulé joue le scénario en lisant vraiment le classeur).

Les racines des blocs (`workspace/data`, `workspace`) sont relatives à `AGENTFLOW_BASE_DIR`
(par défaut le dossier courant). Bases : `AGENTFLOW_DB_URL` (défaut `sqlite:///./agentflow.db`),
`AGENTFLOW_CHECKPOINT_DB` (défaut `./checkpoints.db`).

## API

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/workflows` | Liste des workflows enregistrés (Partie 2, bouton « Ouvrir » du canevas) |
| POST | `/workflows` | Créer un workflow (JSON du canevas) — 201, 409 si l'id existe, 422 si schéma invalide |
| GET, PUT | `/workflows/{id}` | Charger, enregistrer |
| POST | `/workflows/{id}/validate` | `{valid, issues: [{node_id, message, severity}]}` |
| POST | `/workflows/{id}/runs` | `{message, conversation_id?, background?}` → `{run_id, status, output, pending, events}` |
| POST | `/runs/{run_id}/decision` | `{approve, comment?, background?}` : reprend après une pause |
| GET | `/runs/{run_id}` , `/runs/{run_id}/events?after=N` | État ; événements en SSE (en direct tant que `running`) |
| GET | `/runs/{run_id}/tool-calls` | Journal des appels d'outils (fonction, arguments, durée, résultat) |
| GET | `/workflows/{id}/runs` | Historique |

`status` vaut `running` (exécution en arrière-plan), `interrupted` (écriture en attente, détail dans
`pending`), `completed` ou `failed`.

**Mode direct (Partie 2, utilisé par le canevas)** : avec `"background": true`, `POST .../runs` et
`POST .../decision` rendent la main tout de suite (`status: "running"`) et l'agent tourne dans un fil
d'arrière-plan qui enregistre chaque événement dès qu'il est produit. `GET /runs/{id}/events` rejoue
les événements déjà enregistrés (à partir du n° `after`), puis envoie les nouveaux en direct tant que
l'exécution est `running`, et se ferme. Sans `background`, le comportement de la Partie 1 est inchangé.
Le modèle simulé `scenario-notes` (provider `fake`) est enregistré au démarrage de l'API : on peut
répéter la démo depuis le canevas sans clé.
Événements : `node_start`, `tool_call`, `tool_result`, `interrupt`, `message`, `end`, `error`,
avec `node_id` = id du bloc du canevas (pour l'allumer).

## Le contrat JSON

Voir `examples/wf-notes.json` (scénario de démo, rejouable). Format React Flow (`nodes`, `edges`),
un modèle Pydantic par type de bloc dans `agentflow/schema.py` :

- `agent.data` : `provider` (`google`, `groq`, `ollama`, `fake` ; déduit du nom du modèle s'il manque),
  `model`, `temperature`, `system_prompt`, `max_iterations`, `memory` ;
- `excel_tool.data` : `root`, `allow_write`, `human_review` ;
- `fs_tool.data` : `root`, `extensions`, `allow_write`, `allow_delete`, `human_review` ;
- les outils se branchent sur l'Agent avec `"targetHandle": "tools"`.

## Graphe compilé

```
START → modele ─(appels d'outils)→ validation ─(approuvé)→ outils → modele
                 └(réponse finale)→ END        └(refusé)→ modele (ToolMessage « Action refusée »)
```

- `validation` appelle `interrupt()` si le lot contient une écriture d'un bloc où `human_review` est coché ;
- `outils` exécute les appels **un par un** (le parallélisme par défaut de ToolNode corrompait le
  classeur quand le modèle demande cinq écritures dans le même fichier) ;
- checkpointer SQLite : reprise après décision via le `thread_id` de l'exécution ;
- `max_iterations` borne le nombre d'appels au modèle.

## Hypothèses (à valider par le groupe)

1. Exécution **synchrone** par défaut (Partie 1) ; **en arrière-plan** avec `background: true`
   (Partie 2). Le SSE interroge la base toutes les 0,2 s : simple et suffisant pour un seul serveur.
2. Une décision s'applique au **lot entier** d'appels du même tour ; un refus renvoie au modèle un
   message lisible pour chaque appel du lot, puis l'agent continue.
3. Mémoire : avec `memory: true`, réutiliser un `conversation_id` garde l'historique ; sinon chaque
   exécution a son propre fil.
4. Scénario : « Moyenne » = moyenne de la matière (0,4 CC + 0,6 Examen, ABS = 0) en colonne F de
   chaque feuille ; `resultats.xlsx` contient la moyenne générale pondérée par les coefficients de
   `Infos` et le rang (ex aequo au même rang) ; « anciens fichiers » = `notes_M2GL.xlsx`, déplacé dans
   `workspace/archives/`.
5. Deux blocs du même type d'outil sur un Agent sont refusés (noms de fonctions en double).
