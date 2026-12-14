/** Tri de la liste des projets par colonne (#311, liste des projets) : module pur, testé. */

export type SortKey = 'rank' | 'name' | 'weather' | 'progress' | 'budget' | 'score'
export type Sort = { key: SortKey; dir: 'asc' | 'desc' }

export const DEFAULT_SORT: Sort = { key: 'rank', dir: 'asc' }

/** Sens naturel au premier clic : la grosse mer, l'avancement, le budget et la note les plus forts d'abord. */
export function nextSort(current: Sort, key: SortKey): Sort {
  if (current.key === key) return { key, dir: current.dir === 'asc' ? 'desc' : 'asc' }
  return { key, dir: key === 'rank' || key === 'name' ? 'asc' : 'desc' }
}

const SEVERITY = { calm: 0, swell: 1, rough: 2 } as const

interface Sortable {
  rank: number | null
  name: string
  masked?: boolean
}

/**
 * Trie sans perdre le rang comme second critère. Une valeur absente (ligne confidentielle,
 * montant non visible) va toujours en fin de liste, quel que soit le sens.
 */
export function sortProjects<T extends Sortable>(items: readonly T[], sort: Sort, value: (p: T, key: SortKey) => number | string | null): T[] {
  const sign = sort.dir === 'asc' ? 1 : -1
  return [...items].sort((a, b) => {
    const va = value(a, sort.key)
    const vb = value(b, sort.key)
    if (va === null && vb !== null) return 1
    if (vb === null && va !== null) return -1
    if (va !== null && vb !== null && va !== vb) {
      const c = typeof va === 'string' && typeof vb === 'string' ? va.localeCompare(vb, 'fr') : Number(va) - Number(vb)
      if (c) return sign * c
    }
    return (a.rank ?? 999) - (b.rank ?? 999)
  })
}

export const weatherSeverity = (w: 'calm' | 'swell' | 'rough' | null | undefined) => (w ? SEVERITY[w] : null)
