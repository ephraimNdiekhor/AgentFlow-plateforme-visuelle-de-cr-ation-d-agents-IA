/**
 * Panneau de chat (étapes 6 et 7 du parcours) :
 *  - la conversation (message d'accueil, messages, réponse finale en Markdown) ;
 *  - la carte de validation humaine quand l'agent est en pause avant une écriture ;
 *  - la trace en direct : chaque appel d'outil avec ses arguments et son résultat.
 */
import { useEffect, useRef, useState } from 'react'
import Markdown from 'react-markdown'
import type { ActionEnAttente, Evenement } from '../lib/types'
import { useStore } from '../store'

const DEMANDE_DEMO =
  'Calcule la moyenne de chaque étudiant, ajoute une colonne Moyenne, crée resultats.xlsx avec le classement, ' +
  'puis range les anciens fichiers dans un dossier archives'

export function ChatPanel() {
  const messages = useStore((s) => s.messages)
  const execution = useStore((s) => s.execution)
  const accueil = useStore((s) => s.blocs.find((b) => b.type === 'input')?.data.welcome_message as string | undefined)
  const format = useStore((s) => s.blocs.find((b) => b.type === 'output')?.data.format ?? 'markdown')
  const { envoyer, nouvelleConversation } = useStore.getState()
  const [texte, setTexte] = useState('')
  const bas = useRef<HTMLDivElement>(null)

  // Fait défiler jusqu'au dernier message à chaque nouveauté.
  // Accolades obligatoires : un effet ne doit rien renvoyer d'autre qu'une fonction de nettoyage
  // (scrollIntoView renvoie une promesse dans les navigateurs récents).
  useEffect(() => { bas.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages.length, execution.evenements.length])

  const occupe = execution.statut === 'running' || execution.statut === 'interrupted'
  const soumettre = (e: React.FormEvent) => {
    e.preventDefault()
    if (!texte.trim() || occupe) return
    envoyer(texte.trim())
    setTexte('')
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2 text-xs text-slate-500">
        <span>Statut : <Statut s={execution.statut} /></span>
        <button onClick={nouvelleConversation} className="underline hover:text-slate-800" disabled={occupe}>Nouvelle conversation</button>
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        {accueil && <Bulle role="agent">{accueil}</Bulle>}
        {messages.map((m, i) => (
          <Bulle key={i} role={m.role}>
            {m.role === 'agent' && format === 'markdown' ? <div className="markdown whitespace-normal"><Markdown>{m.texte}</Markdown></div> : m.texte}
          </Bulle>
        ))}
        {/* La trace a une hauteur limitée (défilement interne) pour que la carte de validation,
            placée juste en dessous, reste toujours visible. */}
        {execution.evenements.length > 0 && <Trace evenements={execution.evenements} />}
        {execution.enAttente && <CarteValidation actions={execution.enAttente} />}
        <div ref={bas} />
      </div>

      <form onSubmit={soumettre} className="space-y-2 border-t border-slate-200 p-3">
        <textarea
          value={texte}
          onChange={(e) => setTexte(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) soumettre(e) }}
          rows={3}
          placeholder="Votre message à l'agent… (Entrée pour envoyer)"
          className="w-full rounded-md border border-slate-300 px-2 py-1 text-sm"
        />
        <div className="flex gap-2">
          <button type="button" className="text-xs text-slate-500 underline" onClick={() => setTexte(DEMANDE_DEMO)}>
            Demande du scénario
          </button>
          <button type="submit" disabled={occupe || !texte.trim()}
            className="ml-auto rounded-md bg-slate-800 px-4 py-1.5 text-sm text-white disabled:opacity-40">
            {occupe ? 'En cours…' : 'Lancer'}
          </button>
        </div>
      </form>
    </div>
  )
}

function Statut({ s }: { s: string }) {
  const libelle: Record<string, string> = {
    inactif: 'prêt', running: 'en cours', interrupted: 'en attente de validation', completed: 'terminé', failed: 'échec',
  }
  const couleur = s === 'running' ? 'text-blue-600' : s === 'interrupted' ? 'text-orange-600'
    : s === 'failed' ? 'text-red-600' : s === 'completed' ? 'text-green-600' : ''
  return <b className={couleur}>{libelle[s] ?? s}</b>
}

function Bulle({ role, children }: { role: string; children: React.ReactNode }) {
  const style = role === 'utilisateur' ? 'ml-8 bg-slate-800 text-white'
    : role === 'systeme' ? 'bg-slate-100 text-slate-600 text-xs italic' : 'mr-8 bg-violet-50 text-slate-800'
  return <div className={`rounded-lg px-3 py-2 text-sm whitespace-pre-wrap ${style}`}>{children}</div>
}

/**
 * Carte de validation humaine : liste les écritures demandées par l'agent (fonction + arguments).
 * « Approuver » ou « Refuser » envoie POST /runs/{id}/decision ; le graphe LangGraph reprend
 * alors là où interrupt() l'avait arrêté (grâce au checkpointer).
 */
function CarteValidation({ actions }: { actions: ActionEnAttente[] }) {
  const { decider } = useStore.getState()
  const [commentaire, setCommentaire] = useState('')
  const [envoi, setEnvoi] = useState(false)
  const choisir = async (ok: boolean) => {
    setEnvoi(true)
    await decider(ok, commentaire)
    setEnvoi(false)
  }
  return (
    <div className="rounded-lg border-2 border-orange-400 bg-orange-50 p-3 text-sm">
      <p className="mb-2 font-semibold text-orange-800">✋ Validation requise avant écriture</p>
      <ul className="mb-2 space-y-1">
        {actions.map((a) => (
          <li key={a.id}>
            <code className="font-semibold">{a.name}</code>
            <pre className="mt-0.5 max-h-32 overflow-auto rounded bg-white p-1.5 text-[11px]">{JSON.stringify(a.args, null, 2)}</pre>
          </li>
        ))}
      </ul>
      <input value={commentaire} onChange={(e) => setCommentaire(e.target.value)} placeholder="Commentaire (facultatif)"
        className="mb-2 w-full rounded border border-orange-200 px-2 py-1 text-xs" />
      <div className="flex gap-2">
        <button disabled={envoi} onClick={() => choisir(true)} className="flex-1 rounded-md bg-green-600 py-1.5 text-white hover:bg-green-700 disabled:opacity-50">Approuver</button>
        <button disabled={envoi} onClick={() => choisir(false)} className="flex-1 rounded-md bg-red-600 py-1.5 text-white hover:bg-red-700 disabled:opacity-50">Refuser</button>
      </div>
    </div>
  )
}

/** Trace de l'exécution : une ligne par événement, dépliable pour voir arguments et résultats. */
function Trace({ evenements }: { evenements: Evenement[] }) {
  const liste = useRef<HTMLOListElement>(null)
  // Défilement interne automatique : le dernier événement reste visible pendant l'exécution.
  useEffect(() => { liste.current?.scrollTo({ top: liste.current.scrollHeight }) }, [evenements.length])
  return (
    <details open className="rounded-lg border border-slate-200 text-xs">
      <summary className="cursor-pointer px-3 py-1.5 font-semibold text-slate-600">Trace ({evenements.length} événements)</summary>
      <ol ref={liste} className="max-h-72 divide-y divide-slate-100 overflow-y-auto">
        {evenements.map((ev, i) => <LigneTrace key={i} ev={ev} />)}
      </ol>
    </details>
  )
}

function LigneTrace({ ev }: { ev: Evenement }) {
  const court = (s: string, n = 300) => (s.length > n ? s.slice(0, n) + '…' : s)
  switch (ev.type) {
    case 'node_start':
      return <li className="px-3 py-1 text-slate-400">▶ bloc <b>{ev.node_id}</b></li>
    case 'tool_call':
      return (
        <li className="px-3 py-1">
          <span className="text-blue-700">→ {ev.tool}</span>
          <pre className="overflow-x-auto text-[10px] text-slate-500">{court(JSON.stringify(ev.args))}</pre>
        </li>
      )
    case 'tool_result': {
      const echec = ev.status === 'error' || ev.content.startsWith('Erreur')
      return (
        <li className="px-3 py-1">
          <span className={echec ? 'text-red-600' : 'text-green-700'}>← {ev.tool}</span>
          <pre className="overflow-x-auto text-[10px] whitespace-pre-wrap text-slate-500">{court(ev.content)}</pre>
        </li>
      )
    }
    case 'interrupt':
      return <li className="px-3 py-1 text-orange-600">⏸ pause : {ev.actions.map((a) => a.name).join(', ')}</li>
    case 'decision':
      return <li className="px-3 py-1 text-slate-600">{ev.approve ? '✔ approuvé' : '✖ refusé'}{ev.comment ? ` — ${ev.comment}` : ''}</li>
    case 'message':
      return <li className="px-3 py-1 text-violet-700">💬 réponse finale ({ev.content.length} caractères)</li>
    case 'error':
      return <li className="px-3 py-1 text-red-600">✖ {ev.message}</li>
    case 'end':
      return <li className="px-3 py-1 text-slate-400">■ fin du segment : {ev.status}</li>
  }
}
