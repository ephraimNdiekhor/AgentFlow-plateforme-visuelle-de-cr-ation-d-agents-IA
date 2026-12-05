// Les blocs s'allument dans le bon ordre et la pause de validation est bien repérée.
import { describe, expect, it } from 'vitest'
import { appliquerEvenement, demarrer, rejouer } from './execution'
import type { Bloc, Evenement, TypeBloc } from './types'

const bloc = (id: string, type: TypeBloc): Bloc => ({ id, type, position: { x: 0, y: 0 }, data: {} })
const blocs = [bloc('in', 'input'), bloc('agent', 'agent'), bloc('excel', 'excel_tool'), bloc('out', 'output')]

const evs: Evenement[] = [
  { type: 'node_start', ts: 1, node_id: 'agent' },
  { type: 'tool_call', ts: 2, node_id: 'excel', tool: 'excel_ecrire_cellules', args: { fichier: 'a.xlsx' }, call_id: 'c1' },
  { type: 'interrupt', ts: 3, actions: [{ id: 'c1', name: 'excel_ecrire_cellules', args: {} }] },
  { type: 'end', ts: 4, status: 'interrupted', output: null },
]

describe('exécution', () => {
  it("allume l'Entrée au démarrage puis l'Agent", () => {
    let e = demarrer('r1', blocs)
    expect(e.statutsBlocs).toEqual({ in: 'fait' })
    e = appliquerEvenement(e, evs[0], blocs)
    expect(e.statutsBlocs.agent).toBe('actif')
  })

  it("met l'outil concerné en attente lors d'une pause", () => {
    const e = rejouer('r1', evs, blocs)
    expect(e.statut).toBe('interrupted')
    expect(e.enAttente?.[0].name).toBe('excel_ecrire_cellules')
    expect(e.statutsBlocs.excel).toBe('attente')
    expect(e.statutsBlocs.agent).toBe('fait')
  })

  it('termine avec la réponse finale et allume la Sortie', () => {
    const suite: Evenement[] = [
      ...evs,
      { type: 'decision', approve: true },
      { type: 'node_start', ts: 5, node_id: 'excel' },
      { type: 'tool_result', ts: 6, node_id: 'excel', tool: 'excel_ecrire_cellules', call_id: 'c1', status: 'success', content: '3 cellules écrites' },
      { type: 'node_start', ts: 7, node_id: 'agent' },
      { type: 'message', ts: 8, node_id: 'agent', content: 'Fini' },
      { type: 'end', ts: 9, status: 'completed', output: 'Fini' },
    ]
    const e = rejouer('r1', suite, blocs)
    expect(e.statut).toBe('completed')
    expect(e.sortie).toBe('Fini')
    expect(e.enAttente).toBeNull()
    expect(e.statutsBlocs).toMatchObject({ out: 'fait', agent: 'fait', excel: 'fait' })
  })

  it("colore l'outil en rouge si son résultat est une erreur", () => {
    const e = appliquerEvenement(demarrer('r', blocs),
      { type: 'tool_result', ts: 1, node_id: 'excel', tool: 'excel_lire_plage', call_id: 'c', status: 'success', content: 'Erreur : Feuille inconnue : Maths2' }, blocs)
    expect(e.statutsBlocs.excel).toBe('erreur')
  })
})
