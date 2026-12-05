/**
 * Passage canevas <-> JSON du contrat (sauvegarde, export, import).
 *
 * Le sujet précise que le format JSON reprend les nodes/edges de React Flow (toObject()).
 * On part donc de toObject(), puis on ne garde que les champs du contrat : React Flow ajoute
 * des champs internes (selected, dragging, measured...) qui n'ont rien à faire dans le fichier.
 */
import type { Viewport } from '@xyflow/react'
import { BLOCS } from './blocs'
import { POIGNEE_OUTILS } from './connexions'
import type { Bloc, Lien, TypeBloc, WorkflowJson } from './types'

/** Canevas -> JSON envoyé à l'API ou téléchargé. */
export function versJson(id: string, name: string, blocs: Bloc[], liens: Lien[], viewport?: Viewport): WorkflowJson {
  return {
    id,
    name,
    nodes: blocs.map((b) => ({
      id: b.id,
      type: b.type as TypeBloc,
      position: { x: Math.round(b.position.x), y: Math.round(b.position.y) },
      data: { ...b.data },
    })),
    edges: liens.map((l) => ({
      id: l.id,
      source: l.source,
      target: l.target,
      // On n'écrit la poignée que pour les outils : c'est la seule que le backend lit.
      ...(l.targetHandle === POIGNEE_OUTILS ? { targetHandle: POIGNEE_OUTILS } : {}),
    })),
    ...(viewport ? { viewport } : {}),
  }
}

/**
 * JSON (fichier importé ou workflow chargé depuis l'API) -> blocs et liens du canevas.
 * Lève une Error lisible si le fichier n'a pas la bonne forme.
 */
export function depuisJson(json: unknown): { id: string; name: string; blocs: Bloc[]; liens: Lien[]; viewport?: Viewport } {
  if (typeof json !== 'object' || json === null) throw new Error("Le fichier n'est pas un objet JSON.")
  const wf = json as Partial<WorkflowJson>
  if (!Array.isArray(wf.nodes) || !Array.isArray(wf.edges)) throw new Error('Il manque "nodes" ou "edges".')

  const blocs: Bloc[] = wf.nodes.map((n) => {
    if (!(n.type in BLOCS)) throw new Error(`Type de bloc inconnu : ${n.type}`)
    // On complète avec les valeurs par défaut : un JSON écrit à la main peut omettre des champs
    // (ex. "data": {} pour l'Entrée dans l'exemple du sujet).
    const data = { ...BLOCS[n.type].defaut(), ...(n.data ?? {}) } as Record<string, unknown>
    return { id: n.id, type: n.type, position: n.position ?? { x: 0, y: 0 }, data }
  })
  const liens: Lien[] = wf.edges.map((e, i) => ({
    id: e.id ?? `e-${e.source}-${e.target}-${i}`,
    source: e.source,
    target: e.target,
    targetHandle: e.targetHandle ?? null,
    sourceHandle: e.sourceHandle ?? null,
  }))
  return {
    id: wf.id ?? nouvelId('wf'),
    name: wf.name ?? 'Workflow sans nom',
    blocs,
    liens,
    viewport: wf.viewport,
  }
}

/** Petit identifiant lisible, ex. "agent-3f9a". */
export function nouvelId(prefixe: string): string {
  return `${prefixe}-${Math.random().toString(16).slice(2, 6)}`
}
