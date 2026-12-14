import { tr } from './i18n'

/**
 * Projets d'un mois d’équipe en surcharge : les projets que la personne ne lit pas (identifiant vide)
 * ne sont plus cités un par un sous le même libellé, mais comptés (« 2 projets non visibles »,
 * audit pilote 0.1.10, M9 ; N35). Le serveur ne livre rien d'eux : le compte ne révèle rien de plus.
 * Tous confidentiels (le serveur les nomme ainsi, 1.0.6) : « 2 projets confidentiels ».
 */
export function conflictProjects(names: string[], ids: (string | null)[] | undefined): { name: string; id: string | null }[] {
  const slot = names.map((name, k) => ({ name, id: ids?.[k] ?? null }))
  const hidden = slot.filter((s) => s.id === null)
  const unseen = hidden.length
  if (unseen <= 1) return slot
  const confidential = hidden.every((s) => s.name === 'Projet confidentiel')
  const out: { name: string; id: string | null }[] = []
  let placed = false
  for (const s of slot) {
    if (s.id !== null) out.push(s)
    else if (!placed) {
      placed = true
      out.push({ name: tr(confidential ? '{n} projets confidentiels' : '{n} projets non visibles', { n: unseen }), id: null })
    }
  }
  return out
}
