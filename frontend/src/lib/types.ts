/**
 * Types TypeScript du « contrat JSON » partagé avec le backend.
 *
 * Chaque interface ci-dessous est le miroir d'un modèle Pydantic de backend/agentflow/schema.py.
 * Si le backend change un champ, c'est ici qu'il faut le répercuter : TypeScript signalera
 * alors tous les endroits du frontend à corriger.
 */
import type { Edge, Node } from '@xyflow/react'

/** Les 5 types de blocs de la palette (valeur du champ "type" de chaque nœud). */
export type TypeBloc = 'input' | 'agent' | 'excel_tool' | 'fs_tool' | 'output'

// ---------- Configuration ("data") de chaque bloc : miroir de schema.py ----------

export interface InputData {
  welcome_message: string
}

export type Fournisseur = 'google' | 'groq' | 'ollama' | 'fake'

export interface AgentData {
  provider: Fournisseur
  model: string
  temperature: number
  system_prompt: string
  max_iterations: number
  memory: boolean
}

export interface ExcelToolData {
  root: string
  allow_read: boolean
  allow_write: boolean
  human_review: boolean
  max_rows: number
}

export interface FsToolData {
  root: string
  extensions: string[]
  allow_write: boolean
  allow_delete: boolean
  human_review: boolean
  max_read_bytes: number
}

export interface OutputData {
  format: 'text' | 'markdown'
}

/** Associe à chaque type de bloc le type de sa configuration. */
export interface DataParType {
  input: InputData
  agent: AgentData
  excel_tool: ExcelToolData
  fs_tool: FsToolData
  output: OutputData
}

/**
 * Un bloc du canevas = un nœud React Flow dont "data" contient la configuration du bloc.
 * (React Flow exige que data soit un objet ; on garde donc la config telle quelle dans data.)
 */
export type Bloc = Node<Record<string, unknown>, TypeBloc>
export type Lien = Edge

/** Le workflow tel qu'il est échangé avec l'API (POST/PUT /workflows) et exporté en fichier. */
export interface WorkflowJson {
  id: string
  name: string
  nodes: { id: string; type: TypeBloc; position: { x: number; y: number }; data: Record<string, unknown> }[]
  edges: { id?: string; source: string; target: string; sourceHandle?: string | null; targetHandle?: string | null }[]
  viewport?: { x: number; y: number; zoom: number }
}

// ---------- Réponses de l'API ----------

/** Une erreur renvoyée par POST /workflows/{id}/validate (validation.py). */
export interface Probleme {
  node_id: string | null
  message: string
  severity: 'error' | 'warning'
}

/** Une action d'écriture en attente de validation humaine (événement "interrupt"). */
export interface ActionEnAttente {
  id: string // identifiant de l'appel d'outil (call_id)
  name: string // ex. excel_ecrire_cellules
  args: Record<string, unknown>
}

export type StatutRun = 'running' | 'interrupted' | 'completed' | 'failed'

/** Réponse de POST /workflows/{id}/runs, POST /runs/{id}/decision et GET /runs/{id}. */
export interface RunOut {
  run_id: string
  workflow_id: string
  status: StatutRun
  output: string | null
  pending: ActionEnAttente[] | null
  events: Evenement[]
}

/**
 * Événements émis par le moteur (backend/agentflow/runner.py) et diffusés en SSE.
 * Le champ "type" permet à TypeScript de savoir quels autres champs existent (union discriminée).
 */
export type Evenement =
  | { type: 'node_start'; ts: number; node_id: string }
  | { type: 'tool_call'; ts: number; node_id: string | null; tool: string; args: Record<string, unknown>; call_id: string }
  | { type: 'tool_result'; ts: number; node_id: string | null; tool: string; call_id: string; status: string; content: string }
  | { type: 'interrupt'; ts: number; actions: ActionEnAttente[] }
  | { type: 'message'; ts: number; node_id: string; content: string }
  | { type: 'end'; ts: number; status: StatutRun; output: string | null }
  | { type: 'error'; ts: number; message: string }
  | { type: 'decision'; approve: boolean; comment?: string | null }

export const TYPES_EVENEMENTS: Evenement['type'][] = [
  'node_start', 'tool_call', 'tool_result', 'interrupt', 'message', 'end', 'error', 'decision',
]

/** Ligne de l'historique (GET /workflows/{id}/runs). */
export interface RunResume {
  run_id: string
  status: StatutRun
  message: string
  output: string | null
  created_at: string
}
