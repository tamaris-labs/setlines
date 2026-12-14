import { tr } from '../lib/i18n'
import type { Person } from '../lib/people'
import { Select } from './ui/Field'

/**
 * Filtre par personne (D7, P31) : tout le monde, mes cartes, ou une personne du tableau.
 * Ne s'affiche que s'il y a au moins une personne à choisir.
 */
export function PersonFilter({ people, meId, value, onChange }: { people: Person[]; meId?: string | null; value: string; onChange: (v: string) => void }) {
  if (!people.length && !value) return null
  const others = people.filter((p) => p.id !== meId)
  return (
    <span className="w-48 max-lg:w-auto max-lg:min-w-[9rem] max-lg:flex-[2_1_9rem]">
      <Select aria-label={tr('Filtrer par personne')} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{tr('Tout le monde')}</option>
        {meId && <option value={meId}>{tr('Mes cartes')}</option>}
        {others.map((p) => (
          <option key={p.id} value={p.id}>
            {p.name}
          </option>
        ))}
      </Select>
    </span>
  )
}
