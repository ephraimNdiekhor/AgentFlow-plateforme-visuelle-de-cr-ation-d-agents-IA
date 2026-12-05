/**
 * Palette : la liste des blocs à glisser sur le canevas.
 *
 * Glisser-déposer HTML5 natif (comme l'exemple « Drag and Drop » de React Flow) :
 *  1. onDragStart : on range le type du bloc dans dataTransfer ;
 *  2. le canevas (Canvas.tsx, onDrop) relit ce type et crée le bloc à l'endroit du lâcher.
 */
import { BLOCS, FORMAT_DND, ORDRE_PALETTE } from '../lib/blocs'
import type { TypeBloc } from '../lib/types'

export function Palette() {
  const surDebutGlisser = (e: React.DragEvent, type: TypeBloc) => {
    e.dataTransfer.setData(FORMAT_DND, type)
    e.dataTransfer.effectAllowed = 'move'
  }

  return (
    <aside className="flex w-56 shrink-0 flex-col gap-2 border-r border-slate-200 bg-slate-50 p-3">
      <h2 className="text-xs font-semibold tracking-wide text-slate-500">Blocs</h2>
      {ORDRE_PALETTE.map((type) => {
        const def = BLOCS[type]
        return (
          <div
            key={type}
            draggable
            onDragStart={(e) => surDebutGlisser(e, type)}
            className="cursor-grab rounded-lg border border-slate-200 bg-white px-3 py-2 shadow-sm hover:border-slate-400 active:cursor-grabbing"
            title="Glisser sur le canevas"
          >
            <div className="text-sm font-medium text-slate-800">{def.icone} {def.libelle}</div>
            <div className="text-[11px] text-slate-500">{def.description}</div>
          </div>
        )
      })}
      <p className="mt-auto text-[11px] leading-snug text-slate-400">
        Reliez Entrée → Agent → Sortie, puis branchez les outils sous l'Agent (poignée « outils »).
        Suppr efface le bloc ou le lien sélectionné.
      </p>
    </aside>
  )
}
