/**
 * Le canevas React Flow : affiche les blocs et les liens, gère le dépôt depuis la palette
 * et la création des liens (avec vérification des règles de connexion).
 *
 * Mode « contrôlé » : les blocs et les liens vivent dans le store Zustand ; React Flow nous
 * signale chaque modification (onNodesChange, onEdgesChange, onConnect) et nous mettons le
 * store à jour. Ainsi l'export JSON, la sauvegarde et l'exécution lisent toujours le même état.
 */
import { Background, Controls, MiniMap, ReactFlow, useReactFlow, type Connection, type Edge } from '@xyflow/react'
import { useCallback } from 'react'
import { connexionAutorisee } from '../lib/connexions'
import type { TypeBloc } from '../lib/types'
import { useStore } from '../store'
import { nodeTypes } from './nodes/nodeTypes'
import { FORMAT_DND } from '../lib/blocs'

export function Canvas() {
  const blocs = useStore((s) => s.blocs)
  const liens = useStore((s) => s.liens)
  const statuts = useStore((s) => s.execution.statutsBlocs)
  const viewport = useStore((s) => s.viewport)
  const { surChangementsBlocs, surChangementsLiens, connecter, ajouterBloc, selectionner, setViewport } = useStore.getState()
  const { screenToFlowPosition } = useReactFlow()

  // Appelée par React Flow pendant qu'on tire un lien : false = lien impossible.
  const estValide = useCallback(
    (c: Edge | Connection) => connexionAutorisee(c, useStore.getState().blocs, useStore.getState().liens),
    [],
  )

  const surDepot = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault()
      const type = e.dataTransfer.getData(FORMAT_DND) as TypeBloc
      if (!type) return
      // Coordonnées de l'écran -> coordonnées du canevas (qui peut être zoomé ou déplacé).
      const position = screenToFlowPosition({ x: e.clientX, y: e.clientY })
      ajouterBloc(type, { x: position.x - 112, y: position.y - 30 }) // centré sous le curseur
    },
    [screenToFlowPosition, ajouterBloc],
  )

  // Pendant l'exécution, les liens qui partent d'un bloc actif sont animés (pointillés qui défilent).
  const liensAffiches = liens.map((l) => ({
    ...l,
    animated: statuts[l.source] === 'actif' || statuts[l.target] === 'actif',
    className: l.targetHandle === 'tools' ? 'lien-outils' : undefined,
  }))

  return (
    <div className="h-full w-full" onDragOver={(e) => { e.preventDefault(); e.dataTransfer.dropEffect = 'move' }} onDrop={surDepot}>
      <ReactFlow
        nodes={blocs}
        edges={liensAffiches}
        nodeTypes={nodeTypes}
        onNodesChange={surChangementsBlocs}
        onEdgesChange={surChangementsLiens}
        onConnect={connecter}
        isValidConnection={estValide}
        onNodeClick={(_, n) => selectionner(n.id)}
        onPaneClick={() => selectionner(null)}
        // Vue de départ : celle enregistrée avec le workflow, sinon zoom 1. (Pas de fitView automatique :
        // il zoomerait énormément sur le premier bloc déposé. Le recadrage se fait après un import.)
        defaultViewport={viewport ?? { x: 0, y: 0, zoom: 1 }}
        onMoveEnd={(_, v) => setViewport(v)}
        deleteKeyCode={['Delete', 'Backspace']}
      >
        <Background gap={16} />
        <Controls />
        <MiniMap pannable zoomable />
      </ReactFlow>
    </div>
  )
}
