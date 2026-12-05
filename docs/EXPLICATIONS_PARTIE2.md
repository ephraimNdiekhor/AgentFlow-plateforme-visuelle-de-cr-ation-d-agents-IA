# AgentFlow, Partie 2 : le canevas React Flow expliqué pas à pas

Ce document accompagne le code du dossier `frontend/` et les quelques ajouts faits dans `backend/`.
Il explique ce que fait chaque fichier, pourquoi il est écrit ainsi et comment le frontend parle au
backend. Il est écrit pour être relu avant la soutenance : chaque partie se termine par les questions
que le jury peut poser et une réponse possible.

---

## 1. En une minute

La Partie 1 a livré le « cerveau » : les outils Excel et Fichiers, le compilateur qui transforme un
JSON en graphe LangGraph, et l'API FastAPI. La Partie 2 livre le « visage » :

| Exigence du sujet (Partie 2) | Où c'est fait |
|---|---|
| Palette et glisser-déposer | `components/Palette.tsx` → `components/Canvas.tsx` |
| Connexions validées (outil sur la poignée « outils », un seul Agent...) | `lib/connexions.ts` |
| Configuration dans un panneau latéral | `components/ConfigPanel.tsx` |
| Bouton Valider (erreurs par bloc) | `store.ts` → `POST /workflows/{id}/validate`, affichage dans `BlocNode.tsx` |
| Sauvegarde et chargement, export et import JSON | `components/Toolbar.tsx`, `lib/serialisation.ts` |
| Exécution en direct : chat, blocs qui s'allument, trace | `components/ChatPanel.tsx`, `lib/execution.ts`, `lib/api.ts` (SSE) |
| Validation humaine avant écriture | carte « Approuver / Refuser » dans `ChatPanel.tsx` → `POST /runs/{id}/decision` |
| Historique des exécutions | `components/HistoryPanel.tsx` → `GET /workflows/{id}/runs` |

Côté backend, trois petits ajouts rendent le « direct » possible (section 6) : exécution en
arrière-plan, flux SSE qui suit l'exécution en temps réel, et liste des workflows. Les 147 tests de
la Partie 1 passent toujours, 3 tests ont été ajoutés (150 au total). Le frontend a 12 tests
unitaires. Le parcours complet a été joué dans un vrai navigateur (Chrome piloté par Playwright) :
dessin des 5 blocs, 4 liens, un lien interdit refusé, Valider, lancement, 5 pauses approuvées,
réponse finale, historique, export.

---

## 2. Lancer le projet

```bash
# Terminal 1 : l'API
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements.txt
mkdir -p workspace/data && cp examples/workspace/data/notes_M2GL.xlsx workspace/data/
export GOOGLE_API_KEY=...        # pas nécessaire avec le fournisseur « Simulé »
uvicorn agentflow.api:app --reload

# Terminal 2 : le canevas
cd frontend
npm install
npm run dev                      # ouvrir http://localhost:5173
```

Pour répéter sans clé d'API : bouton **Exemple**, cliquer l'Agent, fournisseur **Simulé (sans
réseau)**, **Valider**, onglet **Chat**, **Demande du scénario**, **Lancer**, puis **Approuver**
cinq fois. Avant de recommencer, remettre `notes_M2GL.xlsx` dans `workspace/data/`, car le scénario
le déplace dans `workspace/archives/`.

---

## 3. Vue d'ensemble : le chemin d'un clic

```
 NAVIGATEUR (React)                                  SERVEUR (FastAPI + LangGraph)
 ┌───────────────────────────────┐
 │ Palette ─glisser─► Canevas    │
 │   blocs + liens dans le store │
 │            │                  │
 │  Sauvegarder (JSON du contrat)│── PUT/POST /workflows ──────► SQLite (table workflows)
 │  Valider                      │── POST /workflows/{id}/validate ► validation.py
 │                               │◄── {valid, issues[]} ─────────  (erreurs par bloc)
 │  Chat : « Lancer »            │── POST /workflows/{id}/runs ──► compilateur → graphe LangGraph
 │                               │◄── {run_id, status:"running"}   exécuté dans un fil à part
 │  EventSource (SSE)            │── GET /runs/{id}/events ─────►  chaque événement est écrit
 │   node_start → bloc allumé    │◄── event: node_start ────────   en base dès qu'il arrive,
 │   tool_call / tool_result     │◄── event: tool_call ...           le flux les envoie
 │   interrupt → carte ✋        │◄── event: interrupt, end ─────  pause : interrupt() LangGraph
 │  « Approuver »                │── POST /runs/{id}/decision ───► reprise grâce au checkpointer
 │  EventSource (suite)          │◄── node_start, ..., message, end
 └───────────────────────────────┘
```

La phrase clé du sujet est : « le front ne fait que dessiner et envoyer un JSON ; tout le
savoir-faire IA est dans le compilateur ». Le frontend ne connaît ni LangChain ni LangGraph. Il
produit un JSON, l'envoie, puis affiche les événements qu'il reçoit.

---

## 4. Les choix techniques, et pourquoi

| Choix | Pourquoi |
|---|---|
| **React + Vite + TypeScript** | Imposé par le sujet. Vite démarre en moins d'une seconde et recharge à chaud. TypeScript vérifie que le JSON produit a la forme attendue par le backend. |
| **@xyflow/react (React Flow v13)** | Imposé. Fournit le canevas (zoom, déplacement, liens, poignées). Nous écrivons seulement le *nœud personnalisé* (`BlocNode`) et les règles. La v13 est la version actuelle : les modifications arrivent sous forme de `NodeChangeset`, qu'on applique avec `changes.applyTo(blocs)`. |
| **Zustand** | Imposé. Un seul « store » partagé par le canevas, le panneau, le chat et l'historique, sans faire passer les données de composant en composant. |
| **Tailwind CSS v4** | Imposé. Les styles s'écrivent directement dans les classes (`rounded-lg border ...`). La v4 se branche sur Vite en une ligne (`@import "tailwindcss"`). |
| **Mode contrôlé de React Flow** | Les blocs et liens vivent dans *notre* store, pas dans React Flow. Ainsi l'export, la sauvegarde et l'exécution lisent toujours exactement ce qui est dessiné. |
| **SSE (Server-Sent Events) plutôt que WebSocket** | Le flux ne va que dans un sens (serveur → navigateur). SSE est du HTTP simple, se lit avec `EventSource` (natif dans le navigateur), et passe par le proxy de Vite sans réglage. Les décisions remontent par un POST classique. |
| **Exécution en arrière-plan côté serveur** | En Partie 1, `POST /runs` attendait la fin. Pour voir les blocs s'allumer *pendant* l'exécution, il faut que l'API rende la main tout de suite et que les événements arrivent au fil de l'eau. |
| **Validation par le serveur** | Le bouton Valider appelle `/validate` : une seule source de vérité (`validation.py`), et seul le serveur peut vérifier que les dossiers racines existent. Le frontend ajoute seulement des contrôles *immédiats* pendant qu'on tire un lien. |
| **Proxy Vite `/api`** | Le navigateur appelle `/api/...` sur le même serveur que la page ; Vite transmet à FastAPI. Pas de problème de CORS, et l'adresse de l'API se change à un seul endroit. |
| **localStorage (persist de Zustand)** | Un rechargement de la page ne fait pas perdre le dessin en cours. |
| **Logique pure dans `lib/`** | Les règles (connexions, sérialisation, traduction des événements) sont des fonctions sans React, donc faciles à tester (`npm test`). Les composants ne font qu'afficher et appeler. |

---

## 5. Le contrat JSON : comment le canevas le fabrique

Le JSON est le même que dans le sujet et que `backend/examples/wf-notes.json` :

```json
{ "id": "wf-notes", "name": "Rapport de notes M2GL",
  "nodes": [ {"id": "agent", "type": "agent", "position": {"x": 320, "y": 120},
              "data": {"provider": "google", "model": "gemini-3.5-flash-lite", "temperature": 0, ...}}, ... ],
  "edges": [ {"source": "in", "target": "agent"},
             {"source": "excel", "target": "agent", "targetHandle": "tools"}, ... ] }
```

Trois idées à retenir :

1. **Un bloc du canevas est un nœud React Flow** dont le champ `data` contient la configuration du
   bloc, exactement les champs du modèle Pydantic correspondant (`AgentData`, `ExcelToolConfig`...).
   Ce que l'on tape dans le panneau part donc tel quel dans le JSON.
2. **La poignée « outils » de l'Agent a l'identifiant `tools`.** Quand on relie un outil à cette
   poignée, React Flow met `targetHandle: "tools"` sur le lien. Le compilateur s'en sert pour savoir
   quels outils donner à l'Agent (`relies_a(agent.id, poignee="tools")`).
3. **On part de `toObject()` mais on nettoie.** React Flow ajoute des champs internes (`selected`,
   `dragging`, `measured`...). `versJson()` ne garde que `id`, `type`, `position` et `data` pour les
   blocs, et `id`, `source`, `target` (plus `targetHandle` pour les outils) pour les liens. Les
   positions sont arrondies. Le zoom de la vue (`viewport`) est gardé pour retrouver le même cadrage
   à l'import ; le backend l'ignore.

À l'import (`depuisJson()`), on complète chaque bloc avec ses valeurs par défaut : le JSON du sujet
peut écrire `"data": {}` pour l'Entrée, le canevas affichera quand même un message d'accueil.

---

## 6. Ce qui a changé dans le backend (et pourquoi)

Le backend de la Partie 1 rendait la main à la fin de l'exécution. Pour le direct, quatre ajouts,
tous rétrocompatibles (sans `background`, rien ne change) :

**a) `runner.py` : un rappel `on_event`.** La fonction `executer()` construisait déjà la liste des
événements. On lui passe maintenant, en option, une fonction appelée *à chaque événement*
(`emettre(ev)` remplace `events.append(ev)`). C'est tout.

**b) `api.py` : `"background": true`.** Dans `POST /workflows/{id}/runs` et
`POST /runs/{id}/decision`. Le graphe est compilé tout de suite (une erreur de workflow donne donc
encore un 422 immédiat), le statut passe à `running`, puis `executer()` tourne dans un
`threading.Thread`. Son `on_event` écrit chaque événement dans la ligne `runs` de SQLite. À la fin,
le fil enregistre le statut final (`interrupted`, `completed` ou `failed`).
Le statut passe à `running` *avant* de rendre la main : si quelqu'un clique deux fois sur
« Approuver », la deuxième décision reçoit 409 au lieu de relancer le graphe.

**c) `GET /runs/{id}/events?after=N` en direct.** Le flux SSE lit la base toutes les 0,2 s et envoie
les événements nouveaux, tant que le statut est `running`. Il se ferme ensuite. `after=N` saute les N
événements déjà reçus : après une décision, le navigateur rouvre le flux là où il s'était arrêté.
Chaque événement porte un nom (`event: node_start`) et un numéro (`id: 12`).

**d) `GET /workflows`** pour le bouton « Ouvrir… », et **enregistrement du modèle simulé** au
démarrage pour répéter la démo depuis le canevas sans clé.

Tests ajoutés : `backend/tests/test_live.py` (liste des workflows ; scénario complet en arrière-plan
avec 5 pauses, lecture du SSE à chaque pause ; décision refusée pendant l'exécution).

*Pourquoi interroger la base plutôt qu'une file en mémoire ?* C'est plus simple et l'historique est
gratuit : le flux en direct et le rejeu depuis l'historique lisent la même chose. Pour un seul
serveur et un utilisateur, 0,2 s de délai ne se voit pas.

---

## 7. Fichier par fichier (frontend)

### Configuration

- **`package.json`** : dépendances et commandes (`dev`, `test`, `build`, `lint`, `typecheck`).
- **`vite.config.ts`** : branche React et Tailwind sur Vite, déclare le proxy `/api` → FastAPI
  (avec `rewrite` qui retire le préfixe), et configure Vitest.
- **`index.html`**, **`src/main.tsx`** : la page et le montage de `<App />`. `main.tsx` importe la
  feuille de style de React Flow puis la nôtre.

### `src/lib/` : la logique, sans interface

- **`types.ts`** : le contrat en TypeScript. Chaque interface est le miroir d'un modèle Pydantic de
  `schema.py` (`AgentData` ↔ `AgentData`, etc.). `Evenement` est une *union discriminée* : selon
  `type` (`node_start`, `tool_call`...), TypeScript sait quels champs existent. Si le backend change
  un champ, on le change ici et le compilateur TypeScript montre tous les endroits à corriger.
- **`blocs.ts`** : le catalogue des 5 blocs (libellé, icône, description, configuration par défaut).
  Les valeurs par défaut reprennent celles de `schema.py` ; l'Agent reçoit le prompt du scénario.
  `typeOutilDeFonction` et `FORMAT_DND` (format du glisser-déposer) sont aussi ici.
- **`connexions.ts`** : la fonction `raisonRefus(connexion, blocs, liens)` renvoie `null` si le lien
  est permis, sinon une phrase. Règles : un outil ne va que sur la poignée `tools` d'un Agent ; deux
  outils du même type sur un Agent sont refusés (deux fonctions du même nom, que le backend refuse
  aussi) ; l'Entrée va vers l'Agent, l'Agent vers la Sortie ; pas de boucle sur soi, pas de doublon.
  React Flow l'appelle pendant qu'on tire un lien (`isValidConnection`) : la poignée visée ne
  s'allume pas si c'est interdit.
- **`serialisation.ts`** : `versJson` (canevas → JSON) et `depuisJson` (JSON → canevas, avec
  messages d'erreur lisibles si le fichier est mal formé). Voir section 5.
- **`execution.ts`** : la traduction des événements en état d'affichage. `appliquerEvenement(etat,
  ev, blocs)` renvoie le nouvel état :

  | Événement reçu | Effet à l'écran |
  |---|---|
  | `node_start` | le bloc passe en bleu (« actif », qui pulse) ; le précédent passe en vert (« fait ») |
  | `tool_call` | on retient quel bloc fournit cet appel (`call_id` → bloc) |
  | `tool_result` | si le résultat commence par « Erreur », le bloc outil passe en rouge |
  | `interrupt` | les blocs outils concernés passent en orange (« attente ») ; la carte ✋ apparaît |
  | `message` | réponse finale : la Sortie passe en vert |
  | `end` | fin d'un segment (pause, fin ou échec) ; le statut est mis à jour |
  | `decision` | la carte ✋ disparaît |

  `rejouer()` applique toute une liste d'un coup : c'est ce qui sert à rouvrir une exécution depuis
  l'historique. C'est une fonction pure : même entrée, même sortie, d'où des tests simples.
- **`api.ts`** : une fonction par route. `appel()` centralise `fetch`, transforme les erreurs FastAPI
  (`{"detail": ...}`) en messages lisibles, et signale clairement si l'API n'est pas lancée.
  `sauvegarderWorkflow` fait un PUT, et un POST si le serveur répond 404 : le bouton marche que le
  workflow soit nouveau ou non. `suivreRun` ouvre l'`EventSource`. Deux détails :
  1. le serveur nomme ses événements, donc on écoute chaque type avec `addEventListener` (`onmessage`
     ne reçoit que les événements sans nom) ;
  2. on ferme la connexion à l'événement `end`, sinon `EventSource` se reconnecte tout seul quand le
     serveur ferme le flux.

### `src/store.ts` : l'état global (Zustand)

Contient le workflow (`workflowId`, `nom`, `blocs`, `liens`, `viewport`), l'interface (bloc
sélectionné, onglet, problèmes de validation, notification) et l'exécution (`execution`,
`messages`, `conversationId`). Toutes les actions sont ici :

- **canevas** : `surChangementsBlocs` / `surChangementsLiens` (appliquent les changements de React
  Flow), `connecter` (revérifie la règle et crée le lien), `ajouterBloc` (un seul Agent autorisé),
  `modifierData`, `supprimerBloc` ;
- **fichier / serveur** : `nouveau`, `importer`, `exporter`, `sauvegarder`, `ouvrir`, `valider`
  (sauvegarde puis appelle `/validate` et range les problèmes) ;
- **exécution** : `envoyer` (sauvegarde, `POST /runs` avec `background: true`, puis branche le
  flux), `decider` (`POST /decision`, puis rebranche le flux avec `after` = nombre d'événements déjà
  reçus), `ouvrirRun` (historique), `nouvelleConversation`.

`envoyer` sauvegarde d'abord parce que l'API exécute *la version enregistrée* du workflow : si on
change le prompt puis qu'on lance, c'est bien le nouveau prompt qui est utilisé. Le
`conversationId` est envoyé à chaque message : avec `memory: true`, l'agent se souvient de la
conversation (même `thread_id` côté LangGraph). « Nouvelle conversation » en génère un autre.

`persist` recopie seulement le dessin dans le `localStorage`, pas l'exécution en cours.

### `src/components/` : l'interface

- **`App.tsx`** : la mise en page (barre d'outils, palette, canevas, panneau à trois onglets) et le
  bandeau de notification. `ReactFlowProvider` entoure tout pour que la barre d'outils puisse
  recadrer la vue (`fitView`). Quand l'agent se met en pause, l'onglet Chat s'ouvre seul.
- **`Toolbar.tsx`** : nom du workflow et boutons. *Exporter* fabrique un fichier en mémoire (`Blob`)
  et déclenche son téléchargement ; *Importer* lit le fichier choisi ; *Exemple* charge la copie de
  `wf-notes.json` ; *Ouvrir…* liste les workflows du serveur ; *Valider* et *Sauvegarder* appellent
  le store.
- **`Palette.tsx`** : les 5 blocs, `draggable`. Au début du glisser, on range le type du bloc dans
  `dataTransfer` (glisser-déposer HTML5, comme l'exemple « Drag and Drop » de React Flow).
- **`Canvas.tsx`** : le composant `<ReactFlow>`. `onDrop` relit le type, convertit la position de la
  souris en coordonnées du canevas (`screenToFlowPosition`, car le canevas peut être zoomé) et
  ajoute le bloc. `isValidConnection` branche les règles de `connexions.ts`. Les liens touchant un
  bloc actif sont animés pendant l'exécution.
- **`nodes/BlocNode.tsx`** : l'apparence d'un bloc. Un seul composant pour les 5 types, qui choisit
  ses poignées (`Handle`) :

  | Bloc | Poignées |
  |---|---|
  | Entrée | une sortie à droite |
  | Agent | une entrée à gauche, une sortie à droite, la poignée `tools` en bas (carrée, verte) |
  | Tool01 / Tool02 | une sortie en haut |
  | Sortie | une entrée à gauche |

  La couleur du cadre vient de l'exécution (bleu, orange, rouge, vert) ou, sinon, de la validation
  (pointillés rouges pour une erreur, jaunes pour un avertissement, avec le message sous le bloc).
  Le ✋ indique « validation humaine avant écriture ». Chaque bloc ne lit que *son* statut dans le
  store, donc seul le bloc concerné est redessiné. Le `useShallow` autour du `filter()` évite une
  boucle de rendus (un nouveau tableau à chaque lecture ferait croire à un changement).
  L'entrée de gauche de l'Agent est déclarée avant la poignée `tools` : un lien sans `targetHandle`
  (cas `in → agent` du JSON du sujet) s'accroche à la première poignée d'entrée.
- **`nodes/nodeTypes.ts`** : la table « type → composant » passée à React Flow, définie une fois pour
  toutes (si elle changeait à chaque rendu, React Flow redessinerait tout).
- **`ConfigPanel.tsx`** : un formulaire par type de bloc, avec exactement les paramètres du tableau
  du sujet : message d'accueil ; fournisseur, modèle, température, prompt système, itérations
  maximales, mémoire ; dossier racine, lecture, écriture, validation humaine ; extensions, écriture,
  suppression ; format. Le fournisseur « Simulé » utilise le modèle `scenario-notes` du backend.
- **`ChatPanel.tsx`** : la conversation (le message d'accueil vient du bloc Entrée ; la réponse
  finale est rendue en Markdown si la Sortie est en Markdown), la **trace** (chaque événement :
  appels d'outils avec leurs arguments, résultats, pauses, décisions) et la **carte de validation**
  (fonction et arguments de chaque écriture demandée, commentaire facultatif, Approuver / Refuser).
- **`HistoryPanel.tsx`** : les exécutions du workflow (date, statut, demande, début de la réponse).
  Un clic rejoue la trace ; si l'exécution attend encore une décision, la carte réapparaît.
- **`index.css`** : Tailwind, la poignée « outils » verte, les liens d'outils en pointillés, l'effet
  « battement » du bloc actif, et l'annulation du style par défaut que React Flow donne aux types
  `input` et `output` (ce sont aussi des noms de types intégrés).

### Les tests (`*.test.ts`)

- `connexions.test.ts` : le schéma du sujet est accepté ; outil hors poignée, Entrée sur `tools`,
  boucle, deuxième outil Excel et doublon sont refusés.
- `serialisation.test.ts` : l'exemple du backend est relu puis réécrit conforme (poignée `tools`
  seulement sur les outils) ; champs manquants complétés ; champs internes de React Flow retirés ;
  fichier mal formé refusé.
- `execution.test.ts` : l'Entrée puis l'Agent s'allument ; une pause met l'outil en attente ; la fin
  allume la Sortie ; un résultat « Erreur » met l'outil en rouge.

---

## 8. Une exécution avec pause, étape par étape

1. L'utilisateur tape sa demande et clique **Lancer**. `envoyer()` sauvegarde le workflow (PUT), puis
   envoie `POST /workflows/wf-notes/runs` avec `{message, conversation_id, background: true}`.
2. L'API compile le JSON en graphe LangGraph, crée la ligne `runs` (statut `running`), lance le fil
   d'arrière-plan et répond aussitôt `{run_id: "run-…", status: "running"}`.
3. Le navigateur ouvre `GET /runs/run-…/events?after=0`. L'Entrée est déjà verte.
4. Le graphe entre dans le nœud `modele` : événement `node_start {node_id: "agent"}`, l'Agent devient
   bleu. Le modèle demande `excel_lire_plage` : `tool_call`. Le nœud `outils` s'exécute :
   `node_start {node_id: "excel"}`, puis `tool_result`. La trace se remplit au fil de l'eau.
5. Le modèle demande `excel_ecrire_cellules`. Le nœud `validation` voit une écriture sur un bloc où
   `human_review` est coché et appelle `interrupt()`. LangGraph sauvegarde l'état dans le
   checkpointer SQLite et s'arrête. Événements `interrupt {actions: [...]}` puis
   `end {status: "interrupted"}`. Le navigateur ferme le flux, le bloc Excel devient orange, la carte
   ✋ s'affiche avec les cellules qui seraient écrites.
6. **Approuver** envoie `POST /runs/run-…/decision {approve: true, background: true}`. L'API reprend
   le graphe avec `Command(resume=decision)` sur le même `thread_id` : grâce au checkpointer, il
   repart exactement d'où il s'était arrêté. Le navigateur rouvre le flux avec `after=N`.
7. **Refuser** fait la même chose avec `approve: false` : l'écriture n'est pas faite, le modèle reçoit
   « Action refusée par l'utilisateur » (avec le commentaire s'il y en a un) et continue.
8. Dans le scénario imposé, il y a 5 pauses : les 5 colonnes Moyenne, la création de
   `resultats.xlsx`, son remplissage, le dossier `archives`, le déplacement de `notes_M2GL.xlsx`.
   Le modèle termine par un résumé : `message` (la Sortie devient verte) puis `end {status:
   "completed"}`.

---

## 9. Déroulé conseillé pour la démonstration (10 minutes)

1. **Dessiner** (2 min) : glisser Entrée, Agent, Tool01, Tool02, Sortie. Relier Entrée → Agent →
   Sortie, puis brancher les deux outils sous l'Agent. Montrer qu'un lien Excel → Sortie est refusé.
2. **Configurer** (1 min) : cliquer l'Agent (fournisseur, modèle, prompt, température 0), cliquer
   Tool01 (dossier `workspace/data`, écriture + validation humaine), Tool02 (dossier `workspace`).
3. **Valider** (1 min) : d'abord avec une erreur (vider le modèle) pour montrer le bloc en rouge,
   puis corriger : « Workflow valide ».
4. **Exécuter** (4 min) : Chat, Demande du scénario, Lancer. Commenter les blocs qui s'allument et la
   trace. Approuver chaque écriture ; en refuser une si le jury le demande.
5. **Résultat** (1 min) : ouvrir `resultats.xlsx` et `archives/notes_M2GL.xlsx`.
6. **Historique, export, import** (1 min).

Si le réseau ou la clé posent problème le jour J, le fournisseur « Simulé » rejoue le même
scénario sur le vrai classeur.

**Modifications demandées en direct par le jury, et leur effet :**

- *Retirer Tool02* : supprimer le bloc (ou son lien). Le JSON n'a plus l'outil Fichiers, le
  compilateur ne donne plus les fonctions `fs_*` au modèle. L'agent calcule les moyennes mais ne peut
  plus archiver ; il le dit dans son résumé.
- *Décocher « Écriture » sur Tool01* : les fonctions d'écriture Excel ne sont même plus proposées au
  modèle (la fabrique ne les crée pas). L'agent peut seulement lire.
- *Décocher « Validation humaine »* : plus de pause pour ce bloc ; les écritures s'enchaînent.
- *Changer le prompt* : la sauvegarde automatique avant chaque lancement garantit que le nouveau
  prompt est utilisé dès le message suivant.
- *Mémoire* : avec mémoire, un second message (« et qui est premier ? ») est compris dans le
  contexte du premier. Sans mémoire, chaque message repart de zéro.

---

## 10. Questions probables du jury

**Pourquoi le frontend n'appelle-t-il pas directement le LLM ?** Le sujet sépare les rôles : le
front dessine et envoie un JSON ; le compilateur fabrique l'agent. Les clés d'API restent sur le
serveur, et les règles de sécurité des outils (bac à sable, liste blanche) ne peuvent pas être
contournées depuis le navigateur.

**Comment un bloc « s'allume » ?** Le moteur émet `node_start` avec l'id du bloc du canevas
(`runner.py` traduit le nœud LangGraph `modele` en id de l'Agent, et `outils` en id du bloc outil
appelé). Le store met ce bloc en statut « actif » ; `BlocNode` lit son statut et change de couleur.

**Pourquoi SSE et pas WebSocket ?** L'information ne va que du serveur vers le navigateur ; les
décisions passent par un POST. SSE est plus simple (HTTP normal, `EventSource` natif, reprise avec
`after`).

**Que se passe-t-il si on recharge la page pendant une pause ?** Le dessin est conservé
(localStorage). L'exécution est en base : onglet Historique, clic sur l'exécution « interrupted »,
la carte ✋ réapparaît et on peut décider.

**Comment la reprise après validation fonctionne-t-elle ?** `interrupt()` de LangGraph sauvegarde
l'état du graphe dans le checkpointer SQLite, indexé par `thread_id`. La décision relance le graphe
avec `Command(resume=...)` sur le même `thread_id` : il repart du nœud `validation`.

**Comment empêchez-vous les liens invalides ?** Deux niveaux : immédiat dans le canevas
(`isValidConnection` + `connexions.ts`), et complet sur le serveur au clic sur Valider et à la
compilation (`validation.py`). Le serveur reste la référence.

**Pourquoi Zustand plutôt que `useState` ?** Le même état (blocs, exécution) est lu par cinq
composants éloignés. Avec Zustand, chacun s'abonne à la partie qui l'intéresse et n'est redessiné
que si elle change.

**Pourquoi le statut passe-t-il à `running` avant de rendre la main ?** Pour qu'un double clic sur
Approuver ne relance pas le graphe deux fois : la deuxième décision reçoit 409.

---

## 11. Limites connues et pistes

- Le flux SSE interroge la base toutes les 0,2 s : très bien pour un poste, à remplacer par une file
  en mémoire ou Redis pour beaucoup d'utilisateurs.
- Une décision vaut pour tout le lot d'appels du même tour (hypothèse de la Partie 1) : dans le
  scénario, les 5 colonnes Moyenne s'approuvent d'un coup.
- Le premier « Sauvegarder » d'un nouveau workflow fait un PUT qui répond 404, puis un POST : une
  ligne rouge apparaît dans la console du navigateur, c'est normal.
- Le modèle simulé suit un script : si on refuse une écriture, son résumé final reste celui du
  script. Un vrai modèle tient compte du refus.
- La case « Lecture » de Tool01 est enregistrée dans le JSON (`allow_read`) mais l'outil Excel du
  backend lit toujours : à brancher dans `excel_tool.py` si le groupe le souhaite.
- Pas d'authentification (hors sujet).
- Docker Compose (bonus) : pas encore fait.

---

## 12. Petit glossaire

- **Nœud / bloc** : une boîte du canevas. **Lien (edge)** : une flèche entre deux blocs.
- **Poignée (handle)** : point d'accroche d'un lien sur un bloc. L'Agent a une poignée spéciale
  `tools`.
- **Store** : objet qui contient l'état de l'application, partagé par les composants.
- **SSE** : connexion HTTP que le serveur garde ouverte pour envoyer des événements au fil de l'eau.
- **Checkpointer** : sauvegarde de l'état du graphe LangGraph après chaque étape, ce qui permet la
  pause et la reprise.
- **interrupt()** : fonction LangGraph qui met le graphe en pause en attendant une valeur extérieure
  (ici, la décision humaine).
- **thread_id** : identifiant de la « conversation » côté LangGraph ; même `thread_id` = même
  mémoire.

---

## Captures (dossier `docs/captures/`)

Prises pendant le test du parcours complet dans Chrome, avec le modèle simulé :
`1-canevas.png` (workflow dessiné et configuré), `2-pause-validation.png` (pause avant écriture,
bloc Excel en orange), `3-resultat.png` (réponse finale et trace), `4-erreurs-validation.png`
(bouton Valider : agent sans modèle et dossier inexistant), `5-historique.png`.
