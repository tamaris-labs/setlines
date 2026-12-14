/** Arborescence des dossiers d'un projet : logique sans interface, testée à part. */

export interface FolderLike {
  id: string
  parent_id: string | null
  name: string
}

const byName = (a: FolderLike, b: FolderLike) => a.name.localeCompare(b.name, 'fr')

/** Sous-dossiers directs d'un dossier (null : la racine), triés par nom. */
export function childrenOf<T extends FolderLike>(folders: T[], parent: string | null): T[] {
  return folders.filter((f) => (f.parent_id ?? null) === parent).sort(byName)
}

/** Chemin de la racine jusqu'au dossier, inclus ; protégé contre les cycles. */
export function breadcrumb<T extends FolderLike>(folders: T[], id: string | null): T[] {
  const index = new Map(folders.map((f) => [f.id, f]))
  const out: T[] = []
  const seen = new Set<string>()
  let current = id ? index.get(id) : undefined
  while (current && !seen.has(current.id)) {
    seen.add(current.id)
    out.unshift(current)
    current = current.parent_id ? index.get(current.parent_id) : undefined
  }
  return out
}

/** Tous les dossiers avec leur chemin lisible (« Recette › Procès-verbaux »), dans l'ordre de l'arbre. */
export function folderPaths(folders: FolderLike[]): { id: string; path: string }[] {
  const out: { id: string; path: string }[] = []
  const walk = (parent: string | null, prefix: string, seen: Set<string>) => {
    for (const f of childrenOf(folders, parent)) {
      if (seen.has(f.id)) continue
      const path = prefix ? `${prefix} › ${f.name}` : f.name
      out.push({ id: f.id, path })
      walk(f.id, path, new Set([...seen, f.id]))
    }
  }
  walk(null, '', new Set())
  return out
}
