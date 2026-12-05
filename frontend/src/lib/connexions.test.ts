// Tests des règles de connexion (npm test). Les blocs sont réduits au strict nécessaire.
import { describe, expect, it } from 'vitest'
import { raisonRefus } from './connexions'
import type { Bloc, Lien, TypeBloc } from './types'

const bloc = (id: string, type: TypeBloc): Bloc => ({ id, type, position: { x: 0, y: 0 }, data: {} })
const blocs = [bloc('in', 'input'), bloc('agent', 'agent'), bloc('excel', 'excel_tool'), bloc('excel2', 'excel_tool'),
  bloc('fs', 'fs_tool'), bloc('out', 'output')]

describe('règles de connexion', () => {
  it('accepte le schéma du sujet', () => {
    expect(raisonRefus({ source: 'in', target: 'agent' }, blocs, [])).toBeNull()
    expect(raisonRefus({ source: 'agent', target: 'out' }, blocs, [])).toBeNull()
    expect(raisonRefus({ source: 'excel', target: 'agent', targetHandle: 'tools' }, blocs, [])).toBeNull()
    expect(raisonRefus({ source: 'fs', target: 'agent', targetHandle: 'tools' }, blocs, [])).toBeNull()
  })

  it("refuse un outil ailleurs que sur la poignée « outils »", () => {
    expect(raisonRefus({ source: 'excel', target: 'agent' }, blocs, [])).toMatch(/poignée/)
    expect(raisonRefus({ source: 'excel', target: 'out' }, blocs, [])).toMatch(/poignée/)
  })

  it("refuse l'Entrée sur la poignée outils et les liens incohérents", () => {
    expect(raisonRefus({ source: 'in', target: 'agent', targetHandle: 'tools' }, blocs, [])).toMatch(/outils/)
    expect(raisonRefus({ source: 'in', target: 'out' }, blocs, [])).toMatch(/Agent/)
    expect(raisonRefus({ source: 'out', target: 'agent' }, blocs, [])).not.toBeNull()
    expect(raisonRefus({ source: 'agent', target: 'agent' }, blocs, [])).toMatch(/lui-même/)
  })

  it('refuse deux outils du même type sur un Agent, et les doublons', () => {
    const liens: Lien[] = [{ id: 'l1', source: 'excel', target: 'agent', targetHandle: 'tools' }]
    expect(raisonRefus({ source: 'excel2', target: 'agent', targetHandle: 'tools' }, blocs, liens)).toMatch(/déjà un outil/)
    expect(raisonRefus({ source: 'fs', target: 'agent', targetHandle: 'tools' }, blocs, liens)).toBeNull()
    const l2: Lien[] = [{ id: 'l2', source: 'in', target: 'agent' }]
    expect(raisonRefus({ source: 'in', target: 'agent' }, blocs, l2)).toMatch(/existe déjà/)
  })
})
