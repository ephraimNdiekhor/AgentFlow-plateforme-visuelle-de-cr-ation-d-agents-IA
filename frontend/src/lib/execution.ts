/**
 * Traduction des événements du moteur en état d'affichage (fonction pure, testée).
 *
 * Le backend envoie une suite d'événements (node_start, tool_call, ...). À chaque événement,
 * `appliquerEvenement` calcule le nouvel état : quel bloc est allumé, quelle action attend une
 * validation, quelle est la réponse finale. Le store (store.ts) se contente d'appeler cette
 * fonction ; toute la logique « qui s'allume quand » est donc ici, au même endroit.
 */
import type { ActionEnAttente, Bloc, Evenement, StatutRun } from './types'

/** État visuel d'un bloc pendant une exécution. */
export type StatutBloc = 'actif' | 'fait' | 'attente' | 'erreur'

export interface EtatExecution {
  runId: string | null
  statut: StatutRun | 'inactif'
  evenements: Evenement[] // la trace complète, dans l'ordre
  statutsBlocs: Record<string, StatutBloc> // id du bloc -> état visuel
  enAttente: ActionEnAttente[] | null // écritures à approuver ou refuser
  appelVersBloc: Record<string, string> // call_id -> id du bloc outil (pour la pause)
  sortie: string | null // réponse finale de l'agent
  erreur: string | null
}

export const ETAT_INITIAL: EtatExecution = {
  runId: null,
  statut: 'inactif',
  evenements: [],
  statutsBlocs: {},
  enAttente: null,
  appelVersBloc: {},
  sortie: null,
  erreur: null,
}

/** Les blocs « actifs » deviennent « faits » quand un autre bloc prend la main. */
function eteindre(statuts: Record<string, StatutBloc>): Record<string, StatutBloc> {
  const r: Record<string, StatutBloc> = {}
  for (const [id, s] of Object.entries(statuts)) r[id] = s === 'actif' || s === 'attente' ? 'fait' : s
  return r
}

const idsDuType = (blocs: Bloc[], type: string) => blocs.filter((b) => b.type === type).map((b) => b.id)

/** Début d'une exécution : l'Entrée s'allume (elle vient de recevoir le message). */
export function demarrer(runId: string, blocs: Bloc[]): EtatExecution {
  const statutsBlocs: Record<string, StatutBloc> = {}
  for (const id of idsDuType(blocs, 'input')) statutsBlocs[id] = 'fait'
  return { ...ETAT_INITIAL, runId, statut: 'running', statutsBlocs }
}

export function appliquerEvenement(etat: EtatExecution, ev: Evenement, blocs: Bloc[]): EtatExecution {
  const evenements = [...etat.evenements, ev]
  switch (ev.type) {
    case 'node_start': {
      // Le moteur entre dans un bloc (Agent = appel au modèle ; outil = exécution d'une fonction).
      const statutsBlocs = { ...eteindre(etat.statutsBlocs), [ev.node_id]: 'actif' as const }
      return { ...etat, evenements, statutsBlocs, statut: 'running', enAttente: null }
    }
    case 'tool_call': {
      // Le modèle demande un appel d'outil : on retient quel bloc le fournit (pour la pause).
      const appelVersBloc = ev.node_id ? { ...etat.appelVersBloc, [ev.call_id]: ev.node_id } : etat.appelVersBloc
      return { ...etat, evenements, appelVersBloc }
    }
    case 'tool_result': {
      // Un résultat qui commence par « Erreur » colore le bloc outil en rouge.
      const echec = ev.status === 'error' || ev.content.startsWith('Erreur')
      const statutsBlocs = echec && ev.node_id ? { ...etat.statutsBlocs, [ev.node_id]: 'erreur' as const } : etat.statutsBlocs
      return { ...etat, evenements, statutsBlocs }
    }
    case 'interrupt': {
      // Pause avant écriture : les blocs outils concernés passent en « attente » (orange).
      const statutsBlocs = eteindre(etat.statutsBlocs)
      for (const a of ev.actions) {
        const bloc = etat.appelVersBloc[a.id]
        if (bloc) statutsBlocs[bloc] = 'attente'
      }
      return { ...etat, evenements, statutsBlocs, enAttente: ev.actions }
    }
    case 'message': {
      // Réponse finale : l'Agent a fini, la Sortie s'allume.
      const statutsBlocs = eteindre(etat.statutsBlocs)
      for (const id of idsDuType(blocs, 'output')) statutsBlocs[id] = 'fait'
      return { ...etat, evenements, statutsBlocs, sortie: ev.content }
    }
    case 'error':
      return { ...etat, evenements, erreur: ev.message }
    case 'end': {
      const statutsBlocs = ev.status === 'interrupted' ? etat.statutsBlocs : eteindre(etat.statutsBlocs)
      return { ...etat, evenements, statutsBlocs, statut: ev.status, sortie: ev.output ?? etat.sortie }
    }
    case 'decision':
      return { ...etat, evenements, enAttente: null }
  }
}

/** Rejoue une liste complète d'événements (ex. exécution ouverte depuis l'historique). */
export function rejouer(runId: string, evenements: Evenement[], blocs: Bloc[]): EtatExecution {
  return evenements.reduce((e, ev) => appliquerEvenement(e, ev, blocs), demarrer(runId, blocs))
}
