// Liste à recherche (0.4.1, lot 5) : logique pure du composant `Combobox`, testée à part.
// Spécification : docs/etudes/telephone-action-et-listes.md § 2.

export interface ComboOption {
  id: string
  label: string
  /** Précision affichée à côté du nom (la méthode d'un projet, le poste d'une personne) */
  hint?: string
  /** Groupe d'affichage (« Mes projets », le programme parent, « Équipes »…) */
  group?: string
}

/** Sous ce nombre de choix, un menu natif suffit. */
export const SEARCH_FROM = 8
/** Au-delà, la liste s'ouvre avec la recherche dès qu'on active le champ. */
export const OPEN_FROM = 30
/** Nombre de choix récents gardés. */
export const RECENT_MAX = 3

/** Minuscules sans accents, espaces resserrés, pour comparer des saisies. */
export function normalize(text: string): string {
  return text
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/\s+/g, ' ')
    .trim()
}

/** Garde les choix dont le libellé, l'indice ou le groupe contient chaque mot saisi. */
export function filterOptions(options: readonly ComboOption[], query: string): ComboOption[] {
  const words = normalize(query).split(' ').filter(Boolean)
  if (!words.length) return [...options]
  return options.filter((o) => {
    const haystack = normalize(`${o.label} ${o.hint ?? ''} ${o.group ?? ''}`)
    return words.every((w) => haystack.includes(w))
  })
}

export interface ComboSection {
  /** Titre de la section ; vide pour les choix sans groupe */
  title: string
  options: ComboOption[]
}

/**
 * Ordre d'affichage : « Récents » d'abord (les trois derniers choix encore présents), puis les
 * groupes dans l'ordre reçu, puis le reste sans groupe. Un choix récent n'est pas répété plus bas.
 * Pendant une recherche, pas de section « Récents » : le résultat suit l'ordre reçu.
 */
export function arrange(options: readonly ComboOption[], recentIds: readonly string[], recentTitle: string, searching = false): ComboSection[] {
  const sections: ComboSection[] = []
  const shown = new Set<string>()
  if (!searching) {
    const recent = recentIds
      .map((id) => options.find((o) => o.id === id && o.id !== ''))
      .filter((o): o is ComboOption => Boolean(o))
      .slice(0, RECENT_MAX)
    if (recent.length) {
      sections.push({ title: recentTitle, options: recent })
      recent.forEach((o) => shown.add(o.id))
    }
  }
  const byGroup = new Map<string, ComboOption[]>()
  const loose: ComboOption[] = []
  for (const o of options) {
    if (shown.has(o.id)) continue
    if (o.group) byGroup.set(o.group, [...(byGroup.get(o.group) ?? []), o])
    else loose.push(o)
  }
  // Un choix vide (« Personne ») reste en tête, hors de tout groupe
  const empty = loose.filter((o) => o.id === '')
  if (empty.length) sections.unshift({ title: '', options: empty })
  for (const [title, items] of byGroup) sections.push({ title, options: items })
  const rest = loose.filter((o) => o.id !== '')
  if (rest.length) sections.push({ title: '', options: rest })
  return sections
}

const PREFIX = 'setlines.recent.'

/** Derniers choix de la personne, gardés dans son navigateur seulement. */
export function readRecent(key: string | undefined): string[] {
  if (!key) return []
  try {
    const raw: unknown = JSON.parse(localStorage.getItem(PREFIX + key) ?? '[]')
    return Array.isArray(raw) ? raw.filter((x): x is string => typeof x === 'string').slice(0, RECENT_MAX) : []
  } catch {
    return []
  }
}

/** Ajoute un choix en tête des récents (sans doublon) et renvoie la nouvelle liste. */
export function pushRecent(key: string | undefined, id: string): string[] {
  if (!key || !id) return readRecent(key)
  const next = [id, ...readRecent(key).filter((x) => x !== id)].slice(0, RECENT_MAX)
  try {
    localStorage.setItem(PREFIX + key, JSON.stringify(next))
  } catch {
    /* stockage indisponible : les récents valent pour la session seulement */
  }
  return next
}
