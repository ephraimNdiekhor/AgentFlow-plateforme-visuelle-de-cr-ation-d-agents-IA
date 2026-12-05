/**
 * Client de l'API FastAPI. Une fonction par route utilisée par l'interface.
 *
 * Toutes les URL commencent par /api : en développement, Vite redirige /api vers FastAPI
 * (voir vite.config.ts). On peut changer la base avec la variable VITE_API_URL.
 */
import { TYPES_EVENEMENTS } from './types'
import type { Evenement, Probleme, RunOut, RunResume, WorkflowJson } from './types'

const BASE: string = import.meta.env.VITE_API_URL ?? '/api'

/** Erreur HTTP avec un message lisible (FastAPI renvoie {"detail": ...}). */
export class ErreurApi extends Error {
  readonly status: number
  readonly detail: unknown
  constructor(status: number, detail: unknown) {
    super(ErreurApi.texte(status, detail))
    this.status = status
    this.detail = detail
  }
  static texte(status: number, detail: unknown): string {
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) {
      // 422 Pydantic : [{loc: [...], msg: "..."}] ; 422 compilateur : [{node_id, message}]
      return detail
        .map((d) => (d.msg ? `${(d.loc ?? []).join('.')} : ${d.msg}` : `[${d.node_id ?? 'workflow'}] ${d.message}`))
        .join(' ; ')
    }
    return `Erreur HTTP ${status}`
  }
}

async function appel<T>(methode: string, chemin: string, corps?: unknown): Promise<T> {
  let rep: Response
  try {
    rep = await fetch(BASE + chemin, {
      method: methode,
      headers: corps === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: corps === undefined ? undefined : JSON.stringify(corps),
    })
  } catch {
    throw new Error("Impossible de joindre l'API. Le backend est-il lancé (uvicorn agentflow.api:app) ?")
  }
  const texte = await rep.text()
  const json = texte ? JSON.parse(texte) : null
  if (!rep.ok) throw new ErreurApi(rep.status, json?.detail ?? json)
  return json as T
}

// ---------- Workflows ----------

export const listerWorkflows = () =>
  appel<{ id: string; name: string; updated_at: string }[]>('GET', '/workflows')

export const chargerWorkflow = (id: string) => appel<WorkflowJson>('GET', `/workflows/${encodeURIComponent(id)}`)

/**
 * Enregistre le workflow côté serveur : PUT s'il existe déjà, sinon POST (création).
 * Ainsi le bouton « Sauvegarder » marche dans les deux cas.
 */
export async function sauvegarderWorkflow(wf: WorkflowJson): Promise<WorkflowJson> {
  try {
    return await appel<WorkflowJson>('PUT', `/workflows/${encodeURIComponent(wf.id)}`, wf)
  } catch (e) {
    if (e instanceof ErreurApi && e.status === 404) return appel<WorkflowJson>('POST', '/workflows', wf)
    throw e
  }
}

export const validerWorkflow = (id: string) =>
  appel<{ valid: boolean; issues: Probleme[] }>('POST', `/workflows/${encodeURIComponent(id)}/validate`)

// ---------- Exécutions ----------

/** Lance l'agent en arrière-plan : la réponse arrive tout de suite (status "running"). */
export const lancerRun = (workflowId: string, message: string, conversationId: string) =>
  appel<RunOut>('POST', `/workflows/${encodeURIComponent(workflowId)}/runs`, {
    message,
    conversation_id: conversationId,
    background: true,
  })

/** Approuve ou refuse les écritures en attente ; l'exécution reprend en arrière-plan. */
export const deciderRun = (runId: string, approve: boolean, comment?: string) =>
  appel<RunOut>('POST', `/runs/${runId}/decision`, { approve, comment: comment || null, background: true })

export const lireRun = (runId: string) => appel<RunOut>('GET', `/runs/${runId}`)

export const historique = (workflowId: string) =>
  appel<RunResume[]>('GET', `/workflows/${encodeURIComponent(workflowId)}/runs`)

export const journalOutils = (runId: string) =>
  appel<{ fonction: string; arguments: unknown; duree_ms: number | null; resultat: string; created_at: string }[]>(
    'GET', `/runs/${runId}/tool-calls`)

/**
 * Suit une exécution en direct via Server-Sent Events (GET /runs/{id}/events).
 *
 * - `apres` = nombre d'événements déjà reçus : le serveur ne renvoie que les suivants ;
 * - le serveur nomme chaque événement (« event: node_start »), d'où un addEventListener par type ;
 * - on ferme nous-mêmes la connexion à l'événement "end" : sinon EventSource se reconnecterait
 *   automatiquement quand le serveur termine le flux.
 * Renvoie une fonction pour arrêter l'écoute.
 */
export function suivreRun(runId: string, apres: number, surEvenement: (ev: Evenement) => void,
                          surErreur: (msg: string) => void): () => void {
  const source = new EventSource(`${BASE}/runs/${runId}/events?after=${apres}`)
  for (const type of TYPES_EVENEMENTS) {
    source.addEventListener(type, (m) => {
      const ev = JSON.parse((m as MessageEvent).data) as Evenement
      surEvenement(ev)
      if (ev.type === 'end') source.close()
    })
  }
  source.onerror = () => {
    // readyState CLOSED = le serveur a refusé la connexion (ex. 404) ; sinon EventSource réessaie seul.
    if (source.readyState === EventSource.CLOSED) surErreur('Flux SSE interrompu.')
  }
  return () => source.close()
}
