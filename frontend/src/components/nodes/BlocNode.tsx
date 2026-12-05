/**
 * Nœud personnalisé React Flow : l'apparence d'un bloc sur le canevas.
 *
 * Un seul composant sert aux 5 types de blocs ; il choisit ses poignées (Handle) selon le type :
 *   Entrée  : une sortie à droite                         ● →
 *   Agent   : entrée à gauche, sortie à droite, et la poignée « outils » en bas (id "tools")
 *   Outils  : une sortie en haut, à brancher sous l'Agent
 *   Sortie  : une entrée à gauche
 * Le cadre change de couleur selon l'exécution (actif, en attente, erreur) et selon le
 * résultat du bouton « Valider » (problèmes signalés par le serveur pour ce bloc).
 */
import { Handle, Position, type NodeProps } from '@xyflow/react'
import { memo } from 'react'
import { useShallow } from 'zustand/react/shallow'
import { BLOCS } from '../../lib/blocs'
import { POIGNEE_OUTILS } from '../../lib/connexions'
import type { Bloc, TypeBloc } from '../../lib/types'
import { useStore } from '../../store'

/** Classes Tailwind écrites en entier (Tailwind ne détecte pas les noms construits dynamiquement). */
const PASTILLE: Record<TypeBloc, string> = {
  input: 'bg-sky-100 text-sky-800',
  agent: 'bg-violet-100 text-violet-800',
  excel_tool: 'bg-emerald-100 text-emerald-800',
  fs_tool: 'bg-amber-100 text-amber-800',
  output: 'bg-rose-100 text-rose-800',
}

/** Une ligne de résumé de la configuration, pour lire le canevas sans ouvrir chaque bloc. */
function resume(type: TypeBloc, d: Record<string, unknown>): string {
  switch (type) {
    case 'input':
      return String(d.welcome_message ?? '').slice(0, 40) || '—'
    case 'agent':
      return `${d.provider ?? '?'} · ${d.model || 'aucun modèle'}`
    case 'excel_tool':
      return `${d.root || '?'} · ${d.allow_write ? 'lecture + écriture' : 'lecture seule'}`
    case 'fs_tool':
      return `${d.root || '?'} · ${(d.extensions as string[] | undefined)?.join(' ') ?? ''}`
    case 'output':
      return d.format === 'text' ? 'Texte' : 'Markdown'
  }
}

function BlocNodeBrut({ id, type, data, selected }: NodeProps<Bloc>) {
  const def = BLOCS[type as TypeBloc]
  // Chaque bloc ne lit que SON statut et SES problèmes : il n'est redessiné que s'ils changent.
  const statut = useStore((s) => s.execution.statutsBlocs[id])
  // useShallow : filter() crée un nouveau tableau à chaque appel ; sans useShallow, Zustand croirait
  // que l'état a changé à chaque rendu et redessinerait le bloc en boucle.
  const problemes = useStore(useShallow((s) => s.problemes.filter((p) => p.node_id === id)))
  const erreur = problemes.some((p) => p.severity === 'error')
  const ecriture = (type === 'excel_tool' || type === 'fs_tool') && Boolean(data.allow_write)

  // Priorité visuelle : exécution > validation > sélection.
  const cadre =
    statut === 'actif' ? 'border-blue-500 ring-4 ring-blue-200 bloc-actif'
    : statut === 'attente' ? 'border-orange-500 ring-4 ring-orange-200'
    : statut === 'erreur' ? 'border-red-500 ring-4 ring-red-200'
    : statut === 'fait' ? 'border-green-500'
    : erreur ? 'border-red-500 border-dashed'
    : problemes.length ? 'border-yellow-500 border-dashed'
    : selected ? 'border-slate-800' : 'border-slate-300'

  return (
    <div className={`w-56 rounded-xl border-2 bg-white shadow-sm transition-all ${cadre}`}>
      <div className="flex items-center gap-2 border-b border-slate-100 px-3 py-2">
        <span className={`flex h-7 w-7 items-center justify-center rounded-lg text-base ${PASTILLE[type as TypeBloc]}`}>
          {def.icone}
        </span>
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-semibold text-slate-800">{def.libelle}</div>
          <div className="truncate text-[11px] text-slate-400">{id}</div>
        </div>
        {ecriture && Boolean(data.human_review) && <span title="Validation humaine avant écriture">✋</span>}
      </div>
      <div className="truncate px-3 py-2 text-xs text-slate-600">{resume(type as TypeBloc, data)}</div>
      {problemes.length > 0 && (
        <ul className="border-t border-slate-100 px-3 py-1.5 text-[11px]">
          {problemes.map((p, i) => (
            <li key={i} className={p.severity === 'error' ? 'text-red-600' : 'text-yellow-700'}>• {p.message}</li>
          ))}
        </ul>
      )}

      {/* ----- Poignées (points de connexion) ----- */}
      {/* L'entrée principale est déclarée en PREMIER : un lien sans targetHandle (cas du JSON du sujet,
          "in" -> "agent") s'accroche à la première poignée cible du bloc. */}
      {(type === 'agent' || type === 'output') && <Handle type="target" position={Position.Left} />}
      {(type === 'input' || type === 'agent') && <Handle type="source" position={Position.Right} />}
      {type === 'agent' && (
        <>
          <Handle type="target" id={POIGNEE_OUTILS} position={Position.Bottom} className="poignee-outils" />
          <span className="absolute -bottom-4 left-1/2 ml-3 text-[10px] font-medium text-emerald-700">outils</span>
        </>
      )}
      {(type === 'excel_tool' || type === 'fs_tool') && <Handle type="source" position={Position.Top} className="poignee-outils" />}
    </div>
  )
}

// memo : React Flow redessine souvent ; on évite de redessiner un bloc dont les props n'ont pas changé.
export const BlocNode = memo(BlocNodeBrut)

