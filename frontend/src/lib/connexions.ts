/**
 * Règles de connexion entre blocs (« connexions validées » du barème).
 *
 * React Flow appelle `connexionAutorisee` pendant qu'on tire un lien : si elle renvoie false,
 * le lien n'est pas créé (et la poignée visée ne s'allume pas). Ces règles sont la version
 * « immédiate » côté interface de ce que backend/agentflow/validation.py vérifie côté serveur.
 * Fonction pure (sans React) : facile à tester (lib/connexions.test.ts).
 */
import type { Bloc, Lien, TypeBloc } from './types'

/** Identifiant de la poignée « outils » de l'Agent (le backend attend exactement "tools"). */
export const POIGNEE_OUTILS = 'tools'

const OUTILS: TypeBloc[] = ['excel_tool', 'fs_tool']

export interface Connexion {
  source: string | null
  target: string | null
  sourceHandle?: string | null
  targetHandle?: string | null
}

/** Renvoie null si le lien est permis, sinon la raison du refus (affichée à l'utilisateur). */
export function raisonRefus(c: Connexion, blocs: Bloc[], liens: Lien[]): string | null {
  const src = blocs.find((b) => b.id === c.source)
  const dst = blocs.find((b) => b.id === c.target)
  if (!src || !dst) return 'Bloc introuvable.'
  if (src.id === dst.id) return "Un bloc ne peut pas être relié à lui-même."

  const versOutils = c.targetHandle === POIGNEE_OUTILS

  // 1) Un outil (Tool01 / Tool02) ne se branche que sur la poignée « outils » d'un Agent.
  if (OUTILS.includes(src.type!)) {
    if (dst.type !== 'agent' || !versOutils) return "Un outil se branche sur la poignée « outils » de l'Agent."
    // Deux outils du même type sur un Agent donneraient deux fonctions du même nom : refusé par le backend.
    const dejaLa = liens.some(
      (l) => l.target === dst.id && l.targetHandle === POIGNEE_OUTILS &&
        blocs.find((b) => b.id === l.source)?.type === src.type,
    )
    if (dejaLa) return "Cet Agent a déjà un outil de ce type."
  } else if (versOutils) {
    return 'Seuls les blocs outils se branchent sur la poignée « outils ».'
  }

  // 2) L'Entrée alimente l'Agent ; l'Agent alimente la Sortie.
  if (src.type === 'input' && dst.type !== 'agent') return "L'Entrée se relie à l'Agent."
  if (src.type === 'agent' && dst.type !== 'output') return "L'Agent se relie à la Sortie."
  if (src.type === 'output') return "La Sortie n'a pas de lien sortant."

  // 3) Pas de lien en double.
  const doublon = liens.some(
    (l) => l.source === c.source && l.target === c.target && (l.targetHandle ?? null) === (c.targetHandle ?? null),
  )
  if (doublon) return 'Ce lien existe déjà.'
  return null
}

export function connexionAutorisee(c: Connexion, blocs: Bloc[], liens: Lien[]): boolean {
  return raisonRefus(c, blocs, liens) === null
}
