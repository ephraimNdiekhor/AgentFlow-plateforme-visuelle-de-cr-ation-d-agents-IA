# AgentFlow — plateforme visuelle de création d'agents IA (projet M2 GL)

- `backend/` : outils Tool01 (Excel) et Tool02 (Fichiers), compilateur JSON → LangGraph, API FastAPI. Voir `backend/README.md`.
- `frontend/` : canevas React Flow (palette, connexions, configuration, chat en direct, validation humaine, historique). Voir `frontend/README.md`.
- `docs/EXPLICATIONS_PARTIE2.md` : explication pas à pas de la Partie 2 (chaque fichier, les choix, le lien front/back, la démo, les questions du jury).

Démarrage rapide : lancer l'API (`cd backend && uvicorn agentflow.api:app`), puis le canevas
(`cd frontend && npm install && npm run dev`) et ouvrir http://localhost:5173.
