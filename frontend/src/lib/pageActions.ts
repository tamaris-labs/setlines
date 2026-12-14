import { tr } from './i18n'
/** Rang d'une action dans le menu de l'écran : décisions, puis réglages, puis exports (rc.18, lot RK),
 *  puis imports (0.5.1), puis la saisie rapide (0.7.2) ; une action destructive vient toujours en dernier. */
export type ActionGroup = 'decision' | 'setting' | 'export' | 'import' | 'quick'

export interface PageAction {
  label: string
  href?: string
  /** Adresse d'un fichier à télécharger (.ics, export) : un lien `download`, pas une navigation. */
  download?: string
  onSelect?: () => void
  disabled?: boolean
  title?: string
  /** Nom accessible, quand le libellé visible ne suffit pas (« Décider · 3 » : « Décider, 3
   *  arbitrages vous attendent ») ; il commence par le texte visible (0.8.3) */
  ariaLabel?: string
  /** Sans groupe, une action se range avec les décisions. */
  group?: ActionGroup
  /** Action destructive (supprimer, retirer) : en rouge, dans la dernière section du menu */
  danger?: boolean
}

/**
 * Une entrée de menu d'actions, le seul type des menus « … » (0.7.2, lot 3) : menu d'un écran,
 * d'une ligne, clic droit et appui long. Un intitulé de section ou un filet s'y glissent.
 */
export type Action = PageAction | { heading: string } | 'separator'

/** Vrai pour une action qu'on peut choisir (ni intitulé ni filet) */
export const isChoice = (a: Action): a is PageAction => a !== 'separator' && !('heading' in a)

const RANK: Record<ActionGroup, number> = { decision: 0, setting: 1, export: 2, import: 3, quick: 4 }

/** Le menu en sections : décisions, réglages, exports, imports, saisie rapide, puis les actions
 *  destructives, chacune dans l'ordre donné ; un filet les sépare. */
export function menuSections(actions: PageAction[]): PageAction[][] {
  const sections: PageAction[][] = [[], [], [], [], [], []]
  for (const a of actions) sections[a.danger ? 5 : RANK[a.group ?? 'decision']].push(a)
  return sections.filter((s) => s.length > 0)
}

/** Suit une action : télécharge, navigue ou agit */
export function follow(action: PageAction) {
  if (action.download) {
    const a = document.createElement('a')
    a.href = action.download
    a.download = ''
    a.click()
  } else if (action.href) window.location.hash = action.href
  else action.onSelect?.()
}

/**
 * Répartit les actions secondaires d'un écran : à l'ordinateur, les `inline` premières restent en
 * boutons ; au téléphone, toutes passent derrière l'icône, rangées par groupe.
 */
export function splitActions(secondary: PageAction[], inline: number, mobile: boolean) {
  const shown = mobile ? [] : secondary.slice(0, inline)
  const sections = menuSections(mobile ? secondary : secondary.slice(inline))
  const hidden = sections.flat()
  return {
    shown,
    hidden,
    sections,
    label: tr('Autres actions : {join}', { join: hidden.map((a) => a.label.toLowerCase().replace('…', '')).join(', ') }),
  }
}

// --- Action principale déclarée par l'écran (0.4.1, saisie rapide partout) ---
// Un écran qui a son action principale la déclare (PageActions) ; sinon, le « + » de saisie
// rapide en tient lieu (étude téléphone-action-et-listes, option A). Un seul bouton flottant.

let primaries = 0
const listeners = new Set<() => void>()
const tell = () => listeners.forEach((l) => l())

/** Déclare une action principale tant que l'écran est affiché ; renvoie de quoi la retirer. */
export function registerPrimary(): () => void {
  primaries += 1
  tell()
  return () => {
    primaries -= 1
    tell()
  }
}

export function subscribePrimary(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export const hasPrimary = () => primaries > 0
