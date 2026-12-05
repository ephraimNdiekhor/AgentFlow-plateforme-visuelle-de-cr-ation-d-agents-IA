/**
 * Barre d'outils : nom du workflow et boutons Nouveau, Exemple, Ouvrir, Importer, Exporter,
 * Valider, Sauvegarder (parcours utilisateur, étapes 1, 4, 5 et 8 du sujet).
 */
import { useReactFlow } from '@xyflow/react'
import { useRef, useState } from 'react'
import exemple from '../exemples/wf-notes.json'
import * as api from '../lib/api'
import { useStore } from '../store'

const base = 'rounded-md border px-3 py-1.5 text-sm disabled:opacity-50'
const bouton = `${base} border-slate-300 bg-white text-slate-700 hover:bg-slate-100`
const principal = `${base} border-slate-800 bg-slate-800 text-white hover:bg-slate-700`

export function Toolbar() {
  const nom = useStore((s) => s.nom)
  const workflowId = useStore((s) => s.workflowId)
  const { setNom, nouveau, importer, exporter, sauvegarder, valider, ouvrir, notifier } = useStore.getState()
  const { fitView } = useReactFlow()
  const fichier = useRef<HTMLInputElement>(null)
  const [liste, setListe] = useState<{ id: string; name: string }[] | null>(null)
  const [occupe, setOccupe] = useState(false)

  /** Recadre la vue sur les blocs après un chargement (le JSON importé peut être n'importe où). */
  const recadrer = () => setTimeout(() => fitView({ padding: 0.2, maxZoom: 1 }), 50)

  /** Export : on fabrique un fichier .json en mémoire (Blob) et on déclenche son téléchargement. */
  const telecharger = () => {
    const json = exporter()
    const blob = new Blob([JSON.stringify(json, null, 2)], { type: 'application/json' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `${json.id}.json`
    a.click()
    URL.revokeObjectURL(a.href)
  }

  /** Import : lecture du fichier choisi, puis chargement dans le canevas. */
  const lireFichier = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]
    e.target.value = '' // pour pouvoir réimporter le même fichier
    if (!f) return
    try {
      importer(JSON.parse(await f.text()))
      recadrer()
    } catch {
      notifier('erreur', "Ce fichier n'est pas du JSON valide.")
    }
  }

  const afficherListe = async () => {
    try {
      setListe(await api.listerWorkflows())
    } catch (e) {
      notifier('erreur', (e as Error).message)
    }
  }

  const occuper = (f: () => Promise<unknown>) => async () => {
    setOccupe(true)
    try { await f() } finally { setOccupe(false) }
  }

  return (
    <header className="relative flex items-center gap-2 border-b border-slate-200 bg-white px-4 py-2">
      <span className="mr-2 text-lg font-bold text-slate-800">AgentFlow</span>
      <input
        value={nom}
        onChange={(e) => setNom(e.target.value)}
        className="w-64 rounded-md border border-slate-300 px-2 py-1 text-sm"
        aria-label="Nom du workflow"
      />
      <span className="text-xs text-slate-400">{workflowId}</span>
      <div className="ml-auto flex gap-2">
        <button className={bouton} onClick={() => { if (confirm('Effacer le canevas ?')) nouveau() }}>Nouveau</button>
        <button className={bouton} onClick={() => { importer(exemple); recadrer() }} title="Charge examples/wf-notes.json">Exemple</button>
        <button className={bouton} onClick={afficherListe}>Ouvrir…</button>
        <button className={bouton} onClick={() => fichier.current?.click()}>Importer</button>
        <button className={bouton} onClick={telecharger}>Exporter</button>
        <button className={bouton} disabled={occupe} onClick={occuper(valider)}>Valider</button>
        <button className={principal} disabled={occupe} onClick={occuper(sauvegarder)}>
          Sauvegarder
        </button>
      </div>
      <input ref={fichier} type="file" accept=".json,application/json" className="hidden" onChange={lireFichier} />

      {/* Liste des workflows enregistrés sur le serveur (GET /workflows). */}
      {liste && (
        <div className="absolute top-12 right-40 z-20 w-80 rounded-lg border border-slate-200 bg-white p-2 shadow-lg">
          <div className="mb-1 flex justify-between px-1 text-xs text-slate-500">
            <span>Workflows enregistrés</span>
            <button onClick={() => setListe(null)}>✕</button>
          </div>
          {liste.length === 0 && <p className="p-2 text-sm text-slate-500">Aucun workflow enregistré.</p>}
          {liste.map((w) => (
            <button key={w.id} className="block w-full rounded px-2 py-1 text-left text-sm hover:bg-slate-100"
              onClick={async () => { setListe(null); await ouvrir(w.id); recadrer() }}>
              {w.name} <span className="text-xs text-slate-400">({w.id})</span>
            </button>
          ))}
        </div>
      )}
    </header>
  )
}
