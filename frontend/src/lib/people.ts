/** Qui fait quoi (D7, 0.1.20) : les personnes d'un tableau et le filtre « Mes cartes ». */

export type Person = { id: string; name: string }

/** Personnes distinctes, rangées par nom, à partir des cartes (id et nom de la personne). */
export function peopleOf(rows: { id: string | null | undefined; name: string | null | undefined }[]): Person[] {
  const seen = new Map<string, string>()
  for (const r of rows) if (r.id && r.name && !seen.has(r.id)) seen.set(r.id, r.name)
  return [...seen].map(([id, name]) => ({ id, name })).sort((a, b) => a.name.localeCompare(b.name, 'fr'))
}

/** Une carte passe le filtre : personne choisie (vide = tout le monde). */
export function keeps(filter: string, personId: string | null | undefined): boolean {
  return !filter || personId === filter
}
