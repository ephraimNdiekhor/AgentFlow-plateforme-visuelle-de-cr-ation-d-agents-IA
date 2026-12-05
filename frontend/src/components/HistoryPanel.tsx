/**
 * Historique des exécutions du workflow (étape 8) : GET /workflows/{id}/runs.
 * Cliquer une ligne rouvre l'exécution : sa trace est rejouée dans le panneau Chat, et si elle
 * attend encore une validation, la carte Approuver / Refuser réapparaît.
 */
import { useEffect, useState } from 'react'
import * as api from '../lib/api'
import type { RunResume } from '../lib/types'
import { useStore } from '../store'

export function HistoryPanel() {
  const workflowId = useStore((s) => s.workflowId)
  const statut = useStore((s) => s.execution.statut) // recharge quand une exécution change d'état
  const { ouvrirRun } = useStore.getState()
  const [runs, setRuns] = useState<RunResume[] | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)

  useEffect(() => {
    let annule = false
    api.historique(workflowId)
      .then((r) => { if (!annule) { setRuns(r); setErreur(null) } })
      .catch((e: Error) => { if (!annule) setErreur(e.message.includes('inconnu') ? 'Workflow pas encore sauvegardé.' : e.message) })
    return () => { annule = true }
  }, [workflowId, statut])

  if (erreur) return <p className="p-4 text-sm text-slate-500">{erreur}</p>
  if (!runs) return <p className="p-4 text-sm text-slate-500">Chargement…</p>
  if (runs.length === 0) return <p className="p-4 text-sm text-slate-500">Aucune exécution pour ce workflow.</p>

  const couleur: Record<string, string> = {
    completed: 'bg-green-100 text-green-800', interrupted: 'bg-orange-100 text-orange-800',
    failed: 'bg-red-100 text-red-800', running: 'bg-blue-100 text-blue-800',
  }
  return (
    <ul className="divide-y divide-slate-100">
      {runs.map((r) => (
        <li key={r.run_id}>
          <button onClick={() => ouvrirRun(r.run_id)} className="w-full px-4 py-2 text-left hover:bg-slate-50">
            <div className="flex items-center justify-between text-xs">
              <span className="text-slate-400">{dateLocale(r.created_at)}</span>
              <span className={`rounded px-1.5 py-0.5 ${couleur[r.status] ?? ''}`}>{r.status}</span>
            </div>
            <div className="truncate text-sm text-slate-700">{r.message}</div>
            {r.output && <div className="truncate text-xs text-slate-400">{r.output}</div>}
          </button>
        </li>
      ))}
    </ul>
  )
}

/** SQLite renvoie les dates sans fuseau alors qu'elles sont en UTC : on ajoute « Z » avant d'afficher en heure locale. */
function dateLocale(iso: string): string {
  const avecFuseau = /[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + 'Z'
  return new Date(avecFuseau).toLocaleString('fr-FR')
}
