/**
 * Panneau de configuration : formulaire du bloc sélectionné (étape 3 du parcours).
 *
 * Chaque champ modifie directement data du bloc dans le store (modifierData). Les champs
 * correspondent un pour un aux modèles Pydantic du backend (schema.py) : ce qui est saisi ici
 * part tel quel dans le JSON.
 */
import { BLOCS, MODELES_SUGGERES } from '../lib/blocs'
import type { AgentData, ExcelToolData, FsToolData, InputData, OutputData, TypeBloc } from '../lib/types'
import { useStore } from '../store'

const champ = 'w-full rounded-md border border-slate-300 px-2 py-1 text-sm'

function Ligne({ label, aide, children }: { label: string; aide?: string; children: React.ReactNode }) {
  return (
    <label className="block space-y-1">
      <span className="text-xs font-medium text-slate-600">{label}</span>
      {children}
      {aide && <span className="block text-[11px] text-slate-400">{aide}</span>}
    </label>
  )
}

function Case({ label, checked, onChange, aide }: { label: string; checked: boolean; onChange: (v: boolean) => void; aide?: string }) {
  return (
    <label className="flex items-start gap-2 text-sm text-slate-700">
      <input type="checkbox" className="mt-1" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span>{label}{aide && <span className="block text-[11px] text-slate-400">{aide}</span>}</span>
    </label>
  )
}

export function ConfigPanel() {
  const selection = useStore((s) => s.selection)
  const bloc = useStore((s) => s.blocs.find((b) => b.id === s.selection))
  const problemes = useStore((s) => s.problemes)
  const { modifierData, supprimerBloc } = useStore.getState()

  if (!selection || !bloc) {
    const generaux = problemes.filter((p) => !p.node_id)
    return (
      <div className="space-y-3 p-4 text-sm text-slate-500">
        <p>Cliquez sur un bloc pour le configurer.</p>
        {generaux.map((p, i) => <p key={i} className="text-red-600">• {p.message}</p>)}
      </div>
    )
  }

  const type = bloc.type as TypeBloc
  const maj = (champs: Record<string, unknown>) => modifierData(bloc.id, champs)

  return (
    <div className="space-y-4 p-4">
      <div>
        <h3 className="font-semibold text-slate-800">{BLOCS[type].icone} {BLOCS[type].libelle}</h3>
        <p className="text-xs text-slate-400">id : {bloc.id}</p>
      </div>

      {type === 'input' && <FormEntree d={bloc.data as unknown as InputData} maj={maj} />}
      {type === 'agent' && <FormAgent d={bloc.data as unknown as AgentData} maj={maj} />}
      {type === 'excel_tool' && <FormExcel d={bloc.data as unknown as ExcelToolData} maj={maj} />}
      {type === 'fs_tool' && <FormFichiers d={bloc.data as unknown as FsToolData} maj={maj} />}
      {type === 'output' && <FormSortie d={bloc.data as unknown as OutputData} maj={maj} />}

      <button onClick={() => supprimerBloc(bloc.id)} className="w-full rounded-md border border-red-300 py-1.5 text-sm text-red-600 hover:bg-red-50">
        Supprimer ce bloc
      </button>
    </div>
  )
}

type Props<T> = { d: T; maj: (c: Record<string, unknown>) => void }

function FormEntree({ d, maj }: Props<InputData>) {
  return (
    <Ligne label="Message d'accueil" aide="Affiché en haut du chat.">
      <textarea className={champ} rows={3} value={d.welcome_message} onChange={(e) => maj({ welcome_message: e.target.value })} />
    </Ligne>
  )
}

function FormAgent({ d, maj }: Props<AgentData>) {
  return (
    <>
      <Ligne label="Fournisseur" aide="fake = modèle simulé du backend (répétition sans clé : modèle « scenario-notes »).">
        <select className={champ} value={d.provider}
          onChange={(e) => maj({ provider: e.target.value, model: MODELES_SUGGERES[e.target.value][0] })}>
          <option value="google">Google Gemini</option>
          <option value="groq">GroqCloud</option>
          <option value="ollama">Ollama (local)</option>
          <option value="fake">Simulé (sans réseau)</option>
        </select>
      </Ligne>
      <Ligne label="Modèle">
        {/* datalist : suggestions, mais on peut taper n'importe quel nom de modèle. */}
        <input className={champ} list="modeles" value={d.model} onChange={(e) => maj({ model: e.target.value })} />
        <datalist id="modeles">{MODELES_SUGGERES[d.provider]?.map((m) => <option key={m} value={m} />)}</datalist>
      </Ligne>
      <Ligne label={`Température : ${d.temperature}`} aide="0 = réponses stables et reproductibles (conseillé pour la démo).">
        <input type="range" min={0} max={2} step={0.1} className="w-full" value={d.temperature}
          onChange={(e) => maj({ temperature: Number(e.target.value) })} />
      </Ligne>
      <Ligne label="Prompt système">
        <textarea className={`${champ} font-mono text-xs`} rows={10} value={d.system_prompt}
          onChange={(e) => maj({ system_prompt: e.target.value })} />
      </Ligne>
      <Ligne label="Nombre maximal d'itérations" aide="Nombre maximal d'appels au modèle (1 à 100).">
        <input type="number" min={1} max={100} className={champ} value={d.max_iterations}
          onChange={(e) => maj({ max_iterations: Math.max(1, Math.min(100, Number(e.target.value) || 1)) })} />
      </Ligne>
      <Case label="Mémoire" checked={d.memory} onChange={(v) => maj({ memory: v })}
        aide="Activée : l'agent se souvient des messages précédents de la conversation." />
    </>
  )
}

function FormExcel({ d, maj }: Props<ExcelToolData>) {
  return (
    <>
      <Ligne label="Dossier racine" aide="Relatif au dossier de travail du backend. L'outil ne peut pas en sortir.">
        <input className={champ} value={d.root} onChange={(e) => maj({ root: e.target.value })} />
      </Ligne>
      <Case label="Lecture" checked={d.allow_read} onChange={(v) => maj({ allow_read: v })}
        aide="Enregistrée dans le JSON (allow_read) ; l'outil Excel du backend lit toujours pour l'instant." />
      <Case label="Écriture" checked={d.allow_write} onChange={(v) => maj({ allow_write: v })}
        aide="Sans cette case, les fonctions d'écriture ne sont même pas données au modèle." />
      <Case label="Validation humaine avant écriture" checked={d.human_review} onChange={(v) => maj({ human_review: v })} />
      <Ligne label="Lignes maximum renvoyées au modèle">
        <input type="number" min={1} className={champ} value={d.max_rows} onChange={(e) => maj({ max_rows: Number(e.target.value) || 1 })} />
      </Ligne>
    </>
  )
}

function FormFichiers({ d, maj }: Props<FsToolData>) {
  return (
    <>
      <Ligne label="Dossier racine" aide="Relatif au dossier de travail du backend. L'outil ne peut pas en sortir.">
        <input className={champ} value={d.root} onChange={(e) => maj({ root: e.target.value })} />
      </Ligne>
      <Ligne label="Extensions autorisées" aide="Séparées par des virgules, ex. .xlsx, .csv, .txt">
        {/* defaultValue + onBlur : on découpe la liste quand on quitte le champ, sinon la virgule
            tapée disparaîtrait à chaque frappe. */}
        <input className={champ} key={d.extensions.join()} defaultValue={d.extensions.join(', ')}
          onBlur={(e) => maj({ extensions: e.target.value.split(',').map((x) => x.trim()).filter(Boolean) })} />
      </Ligne>
      <Case label="Écriture" checked={d.allow_write} onChange={(v) => maj({ allow_write: v })} />
      <Case label="Suppression" checked={d.allow_delete} onChange={(v) => maj({ allow_delete: v })} aide="Désactivée par défaut (sécurité)." />
      <Case label="Validation humaine avant écriture" checked={d.human_review} onChange={(v) => maj({ human_review: v })} />
      <Ligne label="Taille maximale de lecture (octets)">
        <input type="number" min={1} className={champ} value={d.max_read_bytes} onChange={(e) => maj({ max_read_bytes: Number(e.target.value) || 1 })} />
      </Ligne>
    </>
  )
}

function FormSortie({ d, maj }: Props<OutputData>) {
  return (
    <Ligne label="Format">
      <select className={champ} value={d.format} onChange={(e) => maj({ format: e.target.value })}>
        <option value="markdown">Markdown</option>
        <option value="text">Texte</option>
      </select>
    </Ligne>
  )
}
