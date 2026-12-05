/**
 * Store Zustand : l'état global de l'application et toutes les actions qui le modifient.
 *
 * Pourquoi un store ? Le canevas, la palette, le panneau de configuration, le chat et
 * l'historique lisent et modifient les mêmes données (blocs, liens, exécution en cours).
 * Plutôt que de faire passer ces données de composant en composant, chacun lit dans le store
 * exactement ce dont il a besoin : useStore((s) => s.blocs). Zustand ne redessine un composant
 * que si la partie qu'il lit a changé.
 *
 * `persist` recopie le workflow dans le localStorage du navigateur : un rechargement de la
 * page ne fait pas perdre le dessin en cours.
 */
import type { Connection, EdgeChangeset, NodeChangeset, Viewport } from '@xyflow/react'
import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import * as api from './lib/api'
import { BLOCS } from './lib/blocs'
import { POIGNEE_OUTILS, raisonRefus } from './lib/connexions'
import { appliquerEvenement, demarrer, ETAT_INITIAL, rejouer, type EtatExecution } from './lib/execution'
import { depuisJson, nouvelId, versJson } from './lib/serialisation'
import type { Bloc, Lien, Probleme, TypeBloc, WorkflowJson } from './lib/types'

export type Onglet = 'config' | 'chat' | 'historique'

export interface MessageChat {
  role: 'utilisateur' | 'agent' | 'systeme'
  texte: string
}

interface Etat {
  // --- Le workflow dessiné ---
  workflowId: string
  nom: string
  blocs: Bloc[]
  liens: Lien[]
  viewport: Viewport | undefined // zoom / déplacement du canevas, gardé à l'export

  // --- Interface ---
  selection: string | null // id du bloc sélectionné (panneau de configuration)
  onglet: Onglet
  problemes: Probleme[] // résultat du dernier « Valider »
  notification: { type: 'info' | 'succes' | 'erreur'; texte: string } | null

  // --- Exécution / chat ---
  execution: EtatExecution
  conversationId: string
  messages: MessageChat[]
  arreterFlux: (() => void) | null

  // --- Actions du canevas ---
  surChangementsBlocs: (changes: NodeChangeset<Bloc>) => void
  surChangementsLiens: (changes: EdgeChangeset<Lien>) => void
  connecter: (c: Connection) => void
  ajouterBloc: (type: TypeBloc, position: { x: number; y: number }) => void
  modifierData: (id: string, maj: Record<string, unknown>) => void
  supprimerBloc: (id: string) => void
  selectionner: (id: string | null) => void
  setOnglet: (o: Onglet) => void
  setNom: (nom: string) => void
  setViewport: (v: Viewport) => void
  notifier: (type: 'info' | 'succes' | 'erreur', texte: string) => void

  // --- Fichier / serveur ---
  nouveau: () => void
  importer: (json: unknown) => void
  exporter: () => WorkflowJson
  sauvegarder: () => Promise<boolean>
  ouvrir: (id: string) => Promise<void>
  valider: () => Promise<void>

  // --- Exécution ---
  envoyer: (message: string) => Promise<void>
  decider: (approuver: boolean, commentaire?: string) => Promise<void>
  ouvrirRun: (runId: string) => Promise<void>
  nouvelleConversation: () => void
}

const nouvelleConv = () => nouvelId('conv') + Date.now().toString(36)

export const useStore = create<Etat>()(
  persist(
    (set, get) => {
      /** Branche le flux SSE d'une exécution sur le store (utilisé au lancement et après une décision). */
      const suivre = (runId: string) => {
        get().arreterFlux?.()
        const deja = get().execution.evenements.length
        const arreter = api.suivreRun(
          runId,
          deja,
          (ev) => {
            const execution = appliquerEvenement(get().execution, ev, get().blocs)
            const messages = [...get().messages]
            if (ev.type === 'message') messages.push({ role: 'agent', texte: ev.content })
            if (ev.type === 'error') messages.push({ role: 'systeme', texte: `Erreur : ${ev.message}` })
            if (ev.type === 'interrupt')
              messages.push({ role: 'systeme', texte: `⏸ L'agent attend votre validation (${ev.actions.length} écriture(s)).` })
            set({ execution, messages, ...(ev.type === 'end' ? { arreterFlux: null } : {}) })
          },
          (msg) => get().notifier('erreur', msg),
        )
        set({ arreterFlux: arreter })
      }

      return {
        workflowId: nouvelId('wf'),
        nom: 'Nouveau workflow',
        blocs: [],
        liens: [],
        viewport: undefined,
        selection: null,
        onglet: 'config',
        problemes: [],
        notification: null,
        execution: ETAT_INITIAL,
        conversationId: nouvelleConv(),
        messages: [],
        arreterFlux: null,

        // React Flow décrit chaque modification (déplacement, sélection, suppression...) sous forme
        // de « changements » ; applyTo les applique à notre tableau de blocs (API @xyflow/react v13).
        surChangementsBlocs: (changes) => {
          const blocs = changes.applyTo(get().blocs)
          // Si le bloc sélectionné vient d'être supprimé (touche Suppr), on ferme son panneau.
          const selection = blocs.some((b) => b.id === get().selection) ? get().selection : null
          set({ blocs, selection })
        },
        surChangementsLiens: (changes) => set({ liens: changes.applyTo(get().liens) }),

        connecter: (c) => {
          const { blocs, liens } = get()
          const refus = raisonRefus(c, blocs, liens)
          if (refus) return get().notifier('erreur', refus) // double sécurité (isValidConnection filtre déjà)
          const lien: Lien = {
            id: `e-${c.source}-${c.target}${c.targetHandle === POIGNEE_OUTILS ? '-tools' : ''}`,
            source: c.source,
            target: c.target,
            sourceHandle: c.sourceHandle,
            targetHandle: c.targetHandle,
          }
          set({ liens: [...liens, lien] })
        },

        ajouterBloc: (type, position) => {
          if (type === 'agent' && get().blocs.some((b) => b.type === 'agent'))
            return get().notifier('erreur', 'Un workflow contient un seul Agent.')
          const bloc: Bloc = { id: nouvelId(type.replace('_tool', '')), type, position, data: { ...BLOCS[type].defaut() } }
          set({ blocs: [...get().blocs, bloc], selection: bloc.id, onglet: 'config' })
        },

        modifierData: (id, maj) =>
          set({ blocs: get().blocs.map((b) => (b.id === id ? { ...b, data: { ...b.data, ...maj } } : b)) }),

        supprimerBloc: (id) =>
          set({
            blocs: get().blocs.filter((b) => b.id !== id),
            liens: get().liens.filter((l) => l.source !== id && l.target !== id),
            selection: null,
          }),

        selectionner: (id) => set(id ? { selection: id, onglet: 'config' } : { selection: null }),
        setOnglet: (onglet) => set({ onglet }),
        setNom: (nom) => set({ nom }),
        setViewport: (viewport) => set({ viewport }),
        notifier: (type, texte) => set({ notification: { type, texte } }),

        // ---------- Fichier / serveur ----------

        nouveau: () => {
          get().arreterFlux?.()
          set({
            workflowId: nouvelId('wf'), nom: 'Nouveau workflow', blocs: [], liens: [], selection: null,
            problemes: [], execution: ETAT_INITIAL, messages: [], conversationId: nouvelleConv(), arreterFlux: null,
          })
        },

        importer: (json) => {
          try {
            const wf = depuisJson(json)
            get().arreterFlux?.()
            set({
              workflowId: wf.id, nom: wf.name, blocs: wf.blocs, liens: wf.liens, viewport: wf.viewport,
              selection: null, problemes: [], execution: ETAT_INITIAL, messages: [], arreterFlux: null,
              conversationId: nouvelleConv(),
            })
            get().notifier('succes', `Workflow « ${wf.name} » chargé (${wf.blocs.length} blocs).`)
          } catch (e) {
            get().notifier('erreur', `Import impossible : ${(e as Error).message}`)
          }
        },

        exporter: () => {
          const { workflowId, nom, blocs, liens, viewport } = get()
          return versJson(workflowId, nom, blocs, liens, viewport)
        },

        sauvegarder: async () => {
          try {
            await api.sauvegarderWorkflow(get().exporter())
            get().notifier('succes', 'Workflow enregistré sur le serveur.')
            return true
          } catch (e) {
            get().notifier('erreur', `Sauvegarde refusée : ${(e as Error).message}`)
            return false
          }
        },

        ouvrir: async (id) => {
          try {
            get().importer(await api.chargerWorkflow(id))
          } catch (e) {
            get().notifier('erreur', (e as Error).message)
          }
        },

        valider: async () => {
          // La validation est faite par le serveur (validation.py) : une seule source de vérité,
          // et il est le seul à pouvoir vérifier que les dossiers racines existent.
          if (!(await get().sauvegarder())) return
          try {
            const r = await api.validerWorkflow(get().workflowId)
            set({ problemes: r.issues })
            const nbErreurs = r.issues.filter((i) => i.severity === 'error').length
            get().notifier(
              r.valid ? 'succes' : 'erreur',
              r.valid
                ? `Workflow valide${r.issues.length ? ` (${r.issues.length} avertissement(s))` : ''}.`
                : `${nbErreurs} erreur(s) : voir les blocs entourés de rouge.`,
            )
          } catch (e) {
            get().notifier('erreur', (e as Error).message)
          }
        },

        // ---------- Exécution ----------

        envoyer: async (message) => {
          const { execution } = get()
          if (execution.statut === 'running' || execution.statut === 'interrupted')
            return get().notifier('erreur', "Une exécution est déjà en cours : terminez-la d'abord.")
          // L'API exécute la version enregistrée du workflow : on sauvegarde donc avant de lancer.
          if (!(await get().sauvegarder())) return
          set({ messages: [...get().messages, { role: 'utilisateur', texte: message }] })
          try {
            const run = await api.lancerRun(get().workflowId, message, get().conversationId)
            set({ execution: demarrer(run.run_id, get().blocs), problemes: [] })
            suivre(run.run_id)
          } catch (e) {
            set({ messages: [...get().messages, { role: 'systeme', texte: (e as Error).message }] })
          }
        },

        decider: async (approuver, commentaire) => {
          const { runId } = get().execution
          if (!runId) return
          try {
            await api.deciderRun(runId, approuver, commentaire)
            set({
              execution: { ...get().execution, enAttente: null, statut: 'running' },
              messages: [...get().messages, { role: 'systeme', texte: approuver ? '✔ Écriture approuvée.' : '✖ Écriture refusée.' }],
            })
            suivre(runId) // reprend l'écoute là où on s'était arrêté
          } catch (e) {
            get().notifier('erreur', (e as Error).message)
          }
        },

        ouvrirRun: async (runId) => {
          try {
            const run = await api.lireRun(runId)
            get().arreterFlux?.()
            const execution = rejouer(run.run_id, run.events, get().blocs)
            set({ execution, arreterFlux: null, onglet: 'chat', messages: [
              { role: 'systeme', texte: `Exécution ${run.run_id} rouverte depuis l'historique (${run.status}).` },
              ...(run.output ? [{ role: 'agent' as const, texte: run.output }] : []),
            ] })
            if (run.status === 'running') suivre(run.run_id) // encore en cours : on raccroche le flux
          } catch (e) {
            get().notifier('erreur', (e as Error).message)
          }
        },

        nouvelleConversation: () => {
          get().arreterFlux?.()
          set({ conversationId: nouvelleConv(), messages: [], execution: ETAT_INITIAL, arreterFlux: null })
        },
      }
    },
    {
      name: 'agentflow-canevas',
      // On ne garde dans le navigateur que le dessin, pas l'exécution en cours.
      partialize: (s) => ({ workflowId: s.workflowId, nom: s.nom, blocs: s.blocs, liens: s.liens, viewport: s.viewport }),
    },
  ),
)
