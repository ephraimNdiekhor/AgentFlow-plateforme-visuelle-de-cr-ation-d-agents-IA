// Le JSON exporté doit rester conforme au contrat du backend (schema.py), aller-retour compris.
import { describe, expect, it } from 'vitest'
import exemple from '../exemples/wf-notes.json'
import { depuisJson, versJson } from './serialisation'

describe('sérialisation', () => {
  it("relit l'exemple du backend et le réécrit à l'identique (au sens du contrat)", () => {
    const wf = depuisJson(exemple)
    expect(wf.blocs).toHaveLength(5)
    const json = versJson(wf.id, wf.name, wf.blocs, wf.liens)
    expect(json.id).toBe('wf-notes')
    expect(json.nodes.map((n) => n.type)).toEqual(['input', 'agent', 'excel_tool', 'fs_tool', 'output'])
    // La poignée "tools" n'est écrite que sur les liens des outils, comme dans le sujet.
    expect(json.edges.filter((e) => e.targetHandle === 'tools').map((e) => e.source).sort()).toEqual(['excel', 'fs'])
    expect(json.edges.find((e) => e.source === 'in')).not.toHaveProperty('targetHandle')
    // Les réglages de l'agent sont conservés.
    const agent = json.nodes.find((n) => n.type === 'agent')!
    expect(agent.data).toMatchObject({ provider: 'google', max_iterations: 15, memory: true })
  })

  it('complète les champs manquants avec les valeurs par défaut', () => {
    const wf = depuisJson({ nodes: [{ id: 'in', type: 'input', position: { x: 0, y: 0 }, data: {} }], edges: [] })
    expect(wf.blocs[0].data.welcome_message).toBeTruthy()
  })

  it("ne recopie pas les champs internes de React Flow", () => {
    const json = versJson('w', 'n', [{ id: 'a', type: 'agent', position: { x: 1.4, y: 2.6 }, data: {}, selected: true, dragging: false }], [])
    expect(json.nodes[0]).toEqual({ id: 'a', type: 'agent', position: { x: 1, y: 3 }, data: {} })
  })

  it('refuse un fichier mal formé', () => {
    expect(() => depuisJson({ nodes: 3 })).toThrow(/nodes/)
    expect(() => depuisJson({ nodes: [{ id: 'x', type: 'inconnu' }], edges: [] })).toThrow(/inconnu/)
  })
})
