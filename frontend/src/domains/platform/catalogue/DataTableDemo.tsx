import { useState } from 'react'

import type { Weather } from '../../../api'
import { WeatherBadge } from '../../../components/WeatherIcon'
import { DataTable, type Column } from '../../../components/ui/DataTable'
import { EmptyState } from '../../../components/ui/EmptyState'
import { ToggleButton } from '../../../components/ui/ToggleButton'
import { day, euros } from '../../../lib/format'
import { tr } from '../../../lib/i18n'
import type { Action } from '../../../lib/pageActions'

interface DemoProject {
  id: string
  name: string
  owner: string
  weather: Weather
  end: string
  budget: number
}

const PROJECTS: DemoProject[] = [
  { id: 'p1', name: tr('Refonte du portail usagers'), owner: 'Claire Martin', weather: 'calm', end: '2027-03-31', budget: 180000 },
  { id: 'p2', name: tr('Migration de la messagerie'), owner: 'Karim Benali', weather: 'swell', end: '2027-01-15', budget: 64000 },
  { id: 'p3', name: tr('Vidéoprotection des écoles'), owner: 'Sophie Laurent', weather: 'rough', end: '2026-12-20', budget: 245000 },
]

const COLUMNS: Column<DemoProject>[] = [
  { key: 'name', header: tr('Projet'), cell: (p) => p.name, primary: true, width: 'wide' },
  { key: 'owner', header: tr('Responsable'), cell: (p) => p.owner, secondary: true },
  { key: 'weather', header: tr('Météo'), cell: (p) => <WeatherBadge weather={p.weather} />, width: 'narrow' },
  { key: 'end', header: tr('Fin prévue'), cell: (p) => day(p.end), width: 'narrow' },
  { key: 'budget', header: tr('Budget'), cell: (p) => euros(p.budget), align: 'end', width: 'narrow' },
]

const actions = (): Action[] => [
  { label: tr('Ouvrir'), onSelect: () => undefined },
  { label: tr('Dupliquer'), onSelect: () => undefined, group: 'setting' },
  'separator',
  { label: tr('Supprimer'), onSelect: () => undefined, danger: true },
]

/**
 * Tableau commun (cahier 0.7, § 10) : deux densités, nom de ligne qui ouvre, menu « … » par ligne,
 * vide de bloc ; au téléphone, une carte par ligne (le responsable y est laissé de côté).
 */
export function DataTableDemo() {
  const [compact, setCompact] = useState(false)
  const [opened, setOpened] = useState<string | null>(null)
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <div>
          <ToggleButton pressed={compact} onPressedChange={setCompact}>
            {tr('Densité compacte')}
          </ToggleButton>
        </div>
        <DataTable
          caption={tr('Projets du portefeuille')}
          columns={COLUMNS}
          rows={PROJECTS}
          rowKey={(p) => p.id}
          density={compact ? 'compact' : 'normal'}
          empty={<EmptyState size="block">{tr('Aucun projet dans ce portefeuille.')}</EmptyState>}
          onRowOpen={(p) => setOpened(p.name)}
          rowActions={actions}
          footer={opened ? tr('Ligne ouverte : {name}', { name: opened }) : tr('{count} projets', { count: PROJECTS.length })}
        />
      </div>
      <DataTable
        caption={tr('Projets du portefeuille, au téléphone en défilement')}
        columns={COLUMNS}
        rows={PROJECTS}
        rowKey={(p) => p.id}
        density="compact"
        phone="scroll"
        empty={<EmptyState size="block">{tr('Aucun projet dans ce portefeuille.')}</EmptyState>}
      />
      <DataTable
        caption={tr('Projets en grosse mer')}
        columns={COLUMNS}
        rows={[]}
        rowKey={(p) => p.id}
        empty={
          <EmptyState size="block" action={<a href="#/design-system" className="sl-link">{tr('Effacer les filtres')}</a>}>
            {tr('Aucun projet ne correspond aux filtres.')}
          </EmptyState>
        }
      />
    </div>
  )
}
