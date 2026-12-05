# AgentFlow — front-end (Partie 2 : le canevas React Flow)

Éditeur visuel d'agents : on glisse des blocs (Entrée, Agent, Tool01 Excel, Tool02 Fichiers, Sortie),
on les relie, on les configure, puis on discute avec l'agent en voyant chaque appel d'outil en direct
et en validant chaque écriture.

Pile : React 19, Vite, TypeScript, `@xyflow/react` (React Flow v13), Zustand, Tailwind CSS v4,
`react-markdown`, Vitest.

## Lancer (2 terminaux)

```bash
# Terminal 1 — l'API (voir ../backend/README.md pour l'installation)
cd backend
mkdir -p workspace/data && cp examples/workspace/data/notes_M2GL.xlsx workspace/data/
export GOOGLE_API_KEY=...             # inutile avec le modèle simulé (fournisseur « Simulé »)
uvicorn agentflow.api:app --reload    # http://127.0.0.1:8000

# Terminal 2 — le canevas (Node 20+)
cd frontend
npm install
npm run dev                           # http://localhost:5173
```

Vite redirige `/api/...` vers `http://127.0.0.1:8000` (voir `vite.config.ts`). Autre adresse :
`AGENTFLOW_API=http://hote:port npm run dev`.

## Commandes

| Commande | Rôle |
|---|---|
| `npm run dev` | Serveur de développement |
| `npm test` | Tests unitaires (règles de connexion, sérialisation JSON, traduction des événements) |
| `npm run typecheck` | Vérification TypeScript |
| `npm run lint` | Analyse statique (oxlint) |
| `npm run build` | Version de production dans `dist/` |

## Répéter la démo sans clé d'API

1. Bouton **Exemple** (charge `src/exemples/wf-notes.json`, copie de `backend/examples/wf-notes.json`).
2. Cliquer l'Agent, choisir le fournisseur **Simulé (sans réseau)** : modèle `scenario-notes`.
3. **Valider**, onglet **Chat**, lien **Demande du scénario**, **Lancer**, puis **Approuver** 5 fois.

Le modèle simulé modifie vraiment le classeur : recopier `notes_M2GL.xlsx` dans `workspace/data/`
(et supprimer `workspace/archives/` et `workspace/data/resultats.xlsx`) avant de recommencer.

## Organisation

```
src/
  main.tsx, App.tsx        point d'entrée, mise en page (palette | canevas | panneau à onglets)
  store.ts                 état global Zustand + toutes les actions (sauvegarde, exécution...)
  lib/types.ts             types du contrat JSON (miroir de backend/agentflow/schema.py)
  lib/blocs.ts             catalogue des 5 blocs (libellés, valeurs par défaut)
  lib/connexions.ts        règles de connexion entre blocs
  lib/serialisation.ts     canevas <-> JSON (export, import, sauvegarde)
  lib/execution.ts         événements du moteur -> blocs allumés, pause, réponse
  lib/api.ts               appels HTTP et flux SSE
  components/              Toolbar, Palette, Canvas, ConfigPanel, ChatPanel, HistoryPanel, nodes/
```

Le document `docs/EXPLICATIONS_PARTIE2.md` explique chaque fichier et chaque choix.
