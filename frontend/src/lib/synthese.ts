import { tr } from './i18n'
/**
 * Suivi interne en quelques mots : les lignes de docs/synthese.md, analysées par l'API, à filtrer
 * par type, par état et par mot. Module pur.
 */

export interface SyntheseRow {
  type: string
  element: string
  state: string
  version: string
  ref: string
}

export const TYPES = [tr('Fonction'), tr('Correction'), tr('Idée'), tr('Version'), tr('Backlog'), tr('Demande')] as const
/** États (docs/methode-de-travail.md) : Prévu = dans une version, Backlog = retenu sans version, Idée = pas décidé */
export const STATES = [tr('Livré'), tr('En cours'), tr('À publier'), tr('Prévu'), tr('Backlog'), tr('Idée'), tr('À décider'), tr('Écarté')] as const

/** Lot SA (rc.21.1) : à l'ouverture, seulement ce qui reste à faire (Backlog et Idée compris, 0.2.2), et une page courte. */
export const OPEN_STATES: string[] = [tr('En cours'), tr('À publier'), tr('Prévu'), tr('Backlog'), tr('Idée'), tr('À décider')]
const PAGE_SIZE = 15

/** Les lignes affichées : toutes, ou la première page. */
export function page<T>(rows: T[], all: boolean, size = PAGE_SIZE): T[] {
  return all ? rows : rows.slice(0, size)
}

export type Tone = 'neutral' | 'accent' | 'calm' | 'swell' | 'rough'

/** Couleur de la pastille d'état : livré au calme, en cours et backlog en accent, à décider et idée en houle. */
export function stateTone(state: string): Tone {
  switch (state) {
    case 'Livré':
      return 'calm'
    case 'En cours':
    case 'Backlog':
      return 'accent'
    case 'Idée':
    case 'À décider':
    case 'À publier':
      return 'swell'
    default:
      return 'neutral'
  }
}

const fold = (s: string) =>
  s
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()

export interface SyntheseFilter {
  types: string[]
  states: string[]
  term: string
}

/** Les lignes retenues : aucun type (ou état) coché vaut « tous » ; le mot ignore les accents. */
export function filterRows(rows: SyntheseRow[], { types, states, term }: SyntheseFilter): SyntheseRow[] {
  const wanted = fold(term.trim())
  return rows.filter(
    (r) =>
      (!types.length || types.includes(r.type)) &&
      (!states.length || states.includes(r.state)) &&
      (!wanted || fold(`${r.element} ${r.version} ${r.ref} ${r.type} ${r.state}`).includes(wanted)),
  )
}

/** Nombre de lignes par valeur d'un champ, dans l'ordre donné ; les valeurs absentes valent 0. */
export function countBy(rows: SyntheseRow[], field: 'type' | 'state', order: readonly string[]): [string, number][] {
  const counts = new Map(order.map((k) => [k, 0]))
  for (const r of rows) counts.set(r[field], (counts.get(r[field]) ?? 0) + 1)
  return [...counts]
}

/** Ajoute ou retire une valeur d'une sélection. */
export function toggle(list: string[], value: string): string[] {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value]
}

export type RefTarget = { kind: 'issue'; label: string; url: string } | { kind: 'doc'; label: string; id: string } | { kind: 'text'; label: string }

const ISSUES = 'https://github.com/tamaris-labs/setlines/issues/'

/**
 * Où mène une référence : « #149 » vers son issue ; « versions/v0.1.0-rc.1.md » ou
 * « reste-a-faire.md » vers le document copié, lisible dans le suivi ; le reste en texte.
 */
export function refTarget(ref: string, documents: readonly string[] = []): RefTarget {
  const r = ref.trim()
  const issue = /^#(\d+)$/.exec(r)
  if (issue) return { kind: 'issue', label: r, url: ISSUES + issue[1] }
  const id = r.replace(/\.md$/, '')
  if (r.endsWith('.md') && documents.includes(id)) {
    // La version est déjà dans sa colonne : le lien d'une note de version dit seulement « notes »
    const label = id.startsWith('versions/') ? 'notes' : id.split('/').pop()!
    return { kind: 'doc', label, id }
  }
  return { kind: 'text', label: r === '—' ? '' : r }
}

/**
 * Gestes sur une ligne du suivi (lot SA, décision D1) : ils ne modifient rien. Ils remplissent un
 * panier, que « Copier pour la session » transforme en texte à coller dans une conversation, qui
 * applique les changements dans le dépôt (seule source).
 */
export type Gesture = { kind: 'drop'; row: SyntheseRow } | { kind: 'priority'; row: SyntheseRow } | { kind: 'state'; row: SyntheseRow; state: string }

const sameRow = (a: SyntheseRow, b: SyntheseRow) => a.type === b.type && a.element === b.element && a.version === b.version

/** Ajoute un geste ; un nouveau geste sur la même ligne remplace le précédent. */
export function addGesture(basket: Gesture[], g: Gesture): Gesture[] {
  return [...basket.filter((b) => !sameRow(b.row, g.row)), g]
}

export function removeGesture(basket: Gesture[], row: SyntheseRow): Gesture[] {
  return basket.filter((b) => !sameRow(b.row, row))
}

export function gestureOf(basket: Gesture[], row: SyntheseRow): Gesture | undefined {
  return basket.find((b) => sameRow(b.row, row))
}

const cell = (s: string) => s.replace(/\|/g, '\\|').replace(/\s+/g, ' ').trim()

function describe(g: Gesture): string {
  if (g.kind === 'drop') return `passer à « Écarté » (était « ${g.row.state} »)`
  if (g.kind === 'priority') return 'passer en priorité : en tête des lignes de son type, avec une issue si elle manque'
  return `passer de « ${g.row.state} » à « ${g.state} »`
}

/** Texte Markdown à coller dans une session : les changements à appliquer dans docs/synthese.md. */
export function basketMarkdown(basket: Gesture[], copiedFrom?: string | null): string {
  if (!basket.length) return ''
  const lines = [
    '## Changements du suivi demandés depuis la console',
    '',
    `Applique ces changements dans \`docs/synthese.md\`${copiedFrom ? ` (copie de la console : commit ${copiedFrom})` : ''}, en commit direct sur \`main\`. Reporte une ligne écartée ou une priorité dans \`docs/reste-a-faire.md\` si elle y figure, et dis-moi ce qui n'a pas pu être appliqué.`,
    '',
    '| Type | Élément | Version | Réf | Changement |',
    '| --- | --- | --- | --- | --- |',
    ...basket.map((g) => `| ${cell(g.row.type)} | ${cell(g.row.element)} | ${cell(g.row.version)} | ${cell(g.row.ref)} | ${describe(g)} |`),
  ]
  return lines.join('\n')
}
