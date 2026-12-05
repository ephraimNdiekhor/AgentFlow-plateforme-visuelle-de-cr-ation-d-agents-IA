/**
 * Table « type de bloc -> composant », passée à <ReactFlow nodeTypes={...}>.
 * Les 5 types utilisent le même composant BlocNode, qui s'adapte au type.
 * Définie hors de tout composant (objet stable) : sinon React Flow la verrait changer à chaque rendu.
 * (Fichier séparé de BlocNode.tsx pour que le rechargement à chaud de Vite fonctionne.)
 */
import { BlocNode } from './BlocNode'

export const nodeTypes = {
  input: BlocNode,
  agent: BlocNode,
  excel_tool: BlocNode,
  fs_tool: BlocNode,
  output: BlocNode,
}
