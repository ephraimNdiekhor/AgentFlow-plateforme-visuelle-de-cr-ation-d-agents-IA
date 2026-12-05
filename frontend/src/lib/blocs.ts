/**
 * Catalogue des blocs de la palette : nom affiché, couleur, description et configuration
 * par défaut. Les valeurs par défaut reprennent celles de backend/agentflow/schema.py.
 */
import type { DataParType, TypeBloc } from './types'

export interface DefinitionBloc<T extends TypeBloc = TypeBloc> {
  type: T
  libelle: string
  description: string
  icone: string
  couleur: string // couleur Tailwind de la bordure / pastille
  defaut: () => DataParType[T]
}

/** Prompt système proposé par défaut : le scénario de démonstration imposé. */
export const PROMPT_DEMO =
  "Tu es l'assistant de la scolarité du Master 2 Génie Logiciel de l'ISI. Tu travailles uniquement avec tes outils. " +
  'Le classeur notes_M2GL.xlsx (dossier de l\'outil Excel) contient une feuille Infos (matières, coefficients, nom de feuille, plage A4:C9) ' +
  'et une feuille par matière (A1:E26 : Matricule, Prénom, Nom, CC (/20), Examen (/20)). ' +
  'Règles : moyenne d\'une matière = 0,4 x CC + 0,6 x Examen ; une cellule ABS compte 0 ; moyenne générale = moyenne des matières pondérée par les coefficients ; arrondis à 2 décimales. ' +
  'Pour la demande habituelle : 1) lis Infos et chaque feuille matière ; 2) écris l\'en-tête Moyenne en F1 et la moyenne de la matière en F2:F26 de chaque feuille ; ' +
  '3) crée resultats.xlsx avec une feuille Classement (Rang, Matricule, Prénom, Nom, Moyenne générale), triée par moyenne décroissante, ex aequo au même rang ; ' +
  '4) crée le dossier archives à la racine de l\'outil Fichiers et déplace-y notes_M2GL.xlsx (chemin data/notes_M2GL.xlsx pour l\'outil Fichiers). ' +
  'Chaque écriture est soumise à validation : si elle est refusée, ne la retente pas et continue. ' +
  'Termine par un résumé en Markdown des fichiers créés, modifiés ou déplacés.'

export const BLOCS: { [T in TypeBloc]: DefinitionBloc<T> } = {
  input: {
    type: 'input',
    libelle: 'Entrée (Chat)',
    description: "Reçoit le message de l'utilisateur",
    icone: '💬',
    couleur: 'sky',
    defaut: () => ({ welcome_message: 'Bonjour, que puis-je faire pour vous ?' }),
  },
  agent: {
    type: 'agent',
    libelle: 'Agent LLM',
    description: 'Raisonne et choisit les outils',
    icone: '🧠',
    couleur: 'violet',
    defaut: () => ({
      provider: 'google',
      model: 'gemini-3.5-flash-lite',
      temperature: 0,
      system_prompt: PROMPT_DEMO,
      max_iterations: 15,
      memory: true,
    }),
  },
  excel_tool: {
    type: 'excel_tool',
    libelle: 'Tool01 — Excel',
    description: 'Lit et écrit des classeurs .xlsx',
    icone: '📊',
    couleur: 'emerald',
    defaut: () => ({ root: 'workspace/data', allow_read: true, allow_write: true, human_review: true, max_rows: 500 }),
  },
  fs_tool: {
    type: 'fs_tool',
    libelle: 'Tool02 — Fichiers',
    description: 'Liste, lit, écrit, déplace des fichiers',
    icone: '📁',
    couleur: 'amber',
    defaut: () => ({
      root: 'workspace',
      extensions: ['.xlsx', '.csv', '.txt'],
      allow_write: true,
      allow_delete: false,
      human_review: true,
      max_read_bytes: 20480,
    }),
  },
  output: {
    type: 'output',
    libelle: 'Sortie',
    description: 'Affiche la réponse finale',
    icone: '📤',
    couleur: 'rose',
    defaut: () => ({ format: 'markdown' }),
  },
}

export const ORDRE_PALETTE: TypeBloc[] = ['input', 'agent', 'excel_tool', 'fs_tool', 'output']

/** Modèles proposés (liste indicative, à vérifier sur la console du fournisseur) pour chaque fournisseur, dans le panneau de l'Agent. */
export const MODELES_SUGGERES: Record<string, string[]> = {
  google: ['gemini-3.5-flash-lite', 'gemini-2.5-flash'],
  groq: ['llama-3.3-70b-versatile', 'openai/gpt-oss-120b', 'qwen/qwen3-32b'],
  ollama: ['qwen3:8b', 'llama3.1:8b'],
  fake: ['scenario-notes'],
}

/** Le préfixe du nom d'une fonction d'outil indique le bloc qui la fournit. */
export function typeOutilDeFonction(fonction: string): TypeBloc | null {
  if (fonction.startsWith('excel_')) return 'excel_tool'
  if (fonction.startsWith('fs_')) return 'fs_tool'
  return null
}

/** Format utilisé pour transporter le type de bloc pendant le glisser-déposer (palette -> canevas). */
export const FORMAT_DND = 'application/agentflow-bloc'
