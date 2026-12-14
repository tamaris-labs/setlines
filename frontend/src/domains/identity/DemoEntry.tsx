import { useState } from 'react'

import type { Persona } from '../../api'
import { Button } from '../../components/ui/Button'
import { cardBox } from '../../components/ui/Card'
import { Segmented } from '../../components/ui/Tabs'
import { availablePaths, DEMO_PATHS, pathPersona, type PathKey, type Reach, type Sector } from '../../lib/demoPaths'
import { tr } from '../../lib/i18n'

/**
 * Entrée simple de la démonstration (1.1.1) : public ou privé, petite équipe ou toute
 * l'organisation, puis la personne proposée et son parcours de dix minutes. Une combinaison dont la
 * personne manque (démonstration d'une autre langue) ne se propose pas.
 */
export function DemoEntry({ list, disabled, onEnter }: { list: Persona[]; disabled: boolean; onEnter: (p: Persona, key: PathKey) => void }) {
  const offered = availablePaths(list)
  const sectors = (['public', 'private'] as Sector[]).filter((s) => offered.some((k) => k.startsWith(s)))
  const [sector, setSector] = useState<Sector>(sectors[0] ?? 'public')
  const reaches = (['team', 'organisation'] as Reach[]).filter((r) => offered.includes(`${sector}-${r}`))
  const [reach, setReach] = useState<Reach>('team')
  const shownReach = reaches.includes(reach) ? reach : reaches[0]
  if (!shownReach) return null
  const key: PathKey = `${sector}-${shownReach}`
  const path = DEMO_PATHS[key]
  const person = pathPersona(list, key)
  if (!person) return null
  return (
    <section aria-labelledby="demo-entry" className={`${cardBox} flex flex-col gap-4 px-5 py-4`}>
      <h3 id="demo-entry" className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Dix minutes pour voir l’essentiel')}</h3>
      <div className="flex flex-wrap gap-x-6 gap-y-3">
        {sectors.length > 1 && (
          <Segmented
            label={tr('Votre organisation')}
            value={sector}
            options={[['public', tr('Collectivité, service public')], ['private', tr('Entreprise')]] as const}
            onChange={setSector}
          />
        )}
        {reaches.length > 1 && (
          <Segmented
            label={tr('Pour qui')}
            value={shownReach}
            options={[['team', tr('Une petite équipe')], ['organisation', tr('Toute l’organisation')]] as const}
            onChange={setReach}
          />
        )}
      </div>
      <div className="flex flex-col gap-1">
        <p className="m-0">
          <span className="font-semibold">{person.user.name}</span>
          {person.user.title && <span className="text-muted">{` · ${person.user.title}`}</span>}
          {person.organisation && <span className="text-muted">{` · ${person.organisation}`}</span>}
        </p>
        {person.recommended && <p className="m-0 text-muted">{tr(person.recommended)}</p>}
      </div>
      <ol className="m-0 flex flex-col gap-1.5 pl-5">
        {path.steps.map((s) => (
          <li key={s.label}>
            <span className="font-medium">{s.label}</span>
            <span className="text-muted">{` : ${s.detail}`}</span>
          </li>
        ))}
      </ol>
      <Button className="self-start" variant="primary" disabled={disabled} title={disabled ? tr('Connexion en cours') : undefined} onClick={() => onEnter(person, key)}>
        {tr('Entrer comme {name}', { name: person.user.name })}
      </Button>
    </section>
  )
}
