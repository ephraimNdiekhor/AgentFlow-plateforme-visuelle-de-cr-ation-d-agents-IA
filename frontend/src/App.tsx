/**
 * Mise en page de l'application :
 *
 *   ┌──────────────────────── Toolbar ────────────────────────┐
 *   │ Palette │          Canevas React Flow         │ Panneau │
 *   │ (blocs) │  (blocs + liens, glisser-déposer)   │ Config / Chat / Historique
 *   └─────────┴─────────────────────────────────────┴─────────┘
 *
 * ReactFlowProvider entoure tout : il permet à la Toolbar et au Canvas d'utiliser
 * useReactFlow() (recadrer la vue, convertir les coordonnées du dépôt).
 */
import { ReactFlowProvider } from '@xyflow/react'
import { useEffect } from 'react'
import { Canvas } from './components/Canvas'
import { ChatPanel } from './components/ChatPanel'
import { ConfigPanel } from './components/ConfigPanel'
import { HistoryPanel } from './components/HistoryPanel'
import { Palette } from './components/Palette'
import { Toolbar } from './components/Toolbar'
import { useStore, type Onglet } from './store'

const ONGLETS: { id: Onglet; libelle: string }[] = [
  { id: 'config', libelle: 'Configuration' },
  { id: 'chat', libelle: 'Chat' },
  { id: 'historique', libelle: 'Historique' },
]

export default function App() {
  const onglet = useStore((s) => s.onglet)
  const enAttente = useStore((s) => s.execution.enAttente)
  const setOnglet = useStore((s) => s.setOnglet)

  // Quand l'agent se met en pause, on bascule sur le chat pour montrer la carte de validation.
  useEffect(() => { if (enAttente) setOnglet('chat') }, [enAttente, setOnglet])

  return (
    <ReactFlowProvider>
      <div className="flex h-screen flex-col bg-slate-100 text-slate-900">
        <Toolbar />
        <div className="flex min-h-0 flex-1">
          <Palette />
          <main className="min-w-0 flex-1"><Canvas /></main>
          <aside className="flex w-[420px] shrink-0 flex-col border-l border-slate-200 bg-white">
            <nav className="flex border-b border-slate-200">
              {ONGLETS.map((o) => (
                <button key={o.id} onClick={() => setOnglet(o.id)}
                  className={`flex-1 py-2 text-sm ${onglet === o.id ? 'border-b-2 border-slate-800 font-semibold' : 'text-slate-500'}`}>
                  {o.libelle}{o.id === 'chat' && enAttente ? ' ✋' : ''}
                </button>
              ))}
            </nav>
            <div className="min-h-0 flex-1 overflow-y-auto">
              {onglet === 'config' && <ConfigPanel />}
              {onglet === 'chat' && <ChatPanel />}
              {onglet === 'historique' && <HistoryPanel />}
            </div>
          </aside>
        </div>
        <Notification />
      </div>
    </ReactFlowProvider>
  )
}

/** Petit bandeau en bas de l'écran (succès / erreur), qui disparaît après 5 secondes. */
function Notification() {
  const notification = useStore((s) => s.notification)
  useEffect(() => {
    if (!notification) return
    const t = setTimeout(() => useStore.setState({ notification: null }), 5000)
    return () => clearTimeout(t)
  }, [notification])
  if (!notification) return null
  const style = notification.type === 'erreur' ? 'bg-red-600' : notification.type === 'succes' ? 'bg-green-600' : 'bg-slate-700'
  return (
    <div className={`fixed bottom-4 left-1/2 z-50 -translate-x-1/2 rounded-lg px-4 py-2 text-sm text-white shadow-lg ${style}`}>
      {notification.texte}
    </div>
  )
}
