import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type Project, type SavedViews, type ViewConfig } from '../../api'
import { Button } from '../../components/ui/Button'
import { Input, Select } from '../../components/ui/Field'
import { Menu, MenuCheck, MenuContent, MenuItem, MenuSeparator, MenuTrigger } from '../../components/ui/Menu'
import { askConfirm } from '../../components/ui/confirm'
import { toast } from '../../components/ui/toast'
import { download } from '../../lib/download'
import { fileName, stem } from '../../lib/exports'
import { localToday } from '../../lib/format'
import { useHidden } from '../../lib/modules'
import { useMe } from '../../lib/session'
import { tr } from '../../lib/i18n'
import { type Sort, type SortKey } from '../../lib/portfolioSort'
import { DEFAULT_COLUMNS, VIEW_COLUMNS, columnsOf, viewTable } from '../../lib/viewColumns'
import { cn } from '../../lib/cn'
import { projectPath } from '../../lib/router'

/**
 * Vues du portefeuille (0.4.3) : choisir une vue enregistrée, enregistrer la sienne, choisir les
 * colonnes, exporter le tableau en Excel. Une vue partagée est créée par le PMO ou
 * l'administration ; chacun peut en faire une copie personnelle et la modifier.
 */
export function ViewsBar({ config, onApply, projects }: { config: ViewConfig; onApply: (c: ViewConfig | null) => void; projects: Project[] }) {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['views'], queryFn: api.views.list })
  const [current, setCurrent] = useState('')
  const [naming, setNaming] = useState(false)
  const [name, setName] = useState('')
  const [shared, setShared] = useState(false)
  const stored = (data: SavedViews) => qc.setQueryData(['views'], data)
  const fail = (e: Error) => toast.error(e.message)
  const add = useMutation({
    mutationFn: () => api.views.add({ name: name.trim(), config, shared }),
    onSuccess: (data) => {
      stored(data)
      const made = data.views.find((v) => v.name === name.trim() && v.shared === shared)
      if (made) setCurrent(made.id)
      setNaming(false)
      setName('')
      toast.success(tr('Vue enregistrée'))
    },
    onError: fail,
  })
  const update = useMutation({ mutationFn: (id: string) => api.views.edit(id, { config }), onSuccess: (d) => { stored(d); toast.success(tr('Vue mise à jour')) }, onError: fail })
  const copy = useMutation({
    mutationFn: (id: string) => api.views.copy(id),
    onSuccess: (d) => {
      stored(d)
      toast.success(tr('Copie personnelle créée'))
    },
    onError: fail,
  })
  const remove = useMutation({
    mutationFn: (id: string) => api.views.remove(id),
    onSuccess: (d) => {
      stored(d)
      setCurrent('')
      onApply(null)
    },
    onError: fail,
  })
  const views = q.data?.views ?? []
  const chosen = views.find((v) => v.id === current)
  const pick = (id: string) => {
    setCurrent(id)
    onApply(views.find((v) => v.id === id)?.config ?? null)
  }
  const toggleColumn = (key: string) => {
    const keys = config.columns.includes(key) ? config.columns.filter((k) => k !== key) : VIEW_COLUMNS.map((c) => c.key).filter((k) => k === key || config.columns.includes(k))
    if (keys.length) onApply({ ...config, columns: keys })
  }
  // Budget détaillé du portefeuille (0.5.0) : une feuille par projet lisible, si l'option est là
  const hiddenModules = useHidden(useMe().data)
  const budgetShown = !hiddenModules.has('budget_detail') && projects.some((p) => p.budget_planned !== null)
  const offered = VIEW_COLUMNS.filter((c) => c.key !== 'score' || !hiddenModules.has('scoring'))
  const budgetXlsx = async () => {
    try {
      download(await api.budget.portfolioXlsx(), `${fileName(stem('budget-portefeuille'), localToday())}.xlsx`)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  const excel = async () => {
    try {
      const table = viewTable(projects, config.columns.filter((k) => k !== 'score' || !hiddenModules.has('scoring')))
      download(await api.views.xlsx({ title: chosen?.name ?? tr('Projets'), ...table }), `${fileName(stem(chosen?.name ?? 'projets'), localToday())}.xlsx`)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  // Au téléphone, le choix d'une vue seulement : colonnes, enregistrement et export Excel à
  // l'ordinateur, où la grille les montre (ergonomie 0.4.3)
  return (
    // Ses boutons rejoignent la barre de l'écran (exports compris), sans boîte à part
    <div className="contents">
      <Select aria-label={tr('Vue enregistrée')} value={current} onChange={(e) => pick(e.target.value)} className="w-56">
        <option value="">{tr('Vue par défaut')}</option>
        {views.some((v) => v.shared) && (
          <optgroup label={tr('Partagées')}>
            {views.filter((v) => v.shared).map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
          </optgroup>
        )}
        {views.some((v) => !v.shared) && (
          <optgroup label={tr('Les miennes')}>
            {views.filter((v) => !v.shared).map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
          </optgroup>
        )}
      </Select>
      <Menu>
        <MenuTrigger asChild>
          <Button size="sm" variant="ghost" className="max-lg:hidden">{tr('Colonnes')}</Button>
        </MenuTrigger>
        <MenuContent>
          {offered.map((c) => (
            <MenuCheck key={c.key} checked={config.columns.includes(c.key)} onChange={() => toggleColumn(c.key)}>
              {c.label()}
            </MenuCheck>
          ))}
          <MenuSeparator />
          <MenuItem onSelect={() => onApply({ ...config, columns: DEFAULT_COLUMNS })}>{tr('Colonnes par défaut')}</MenuItem>
        </MenuContent>
      </Menu>
      {naming ? (
        <form
          className="flex flex-wrap items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            if (name.trim()) add.mutate()
          }}
        >
          <Input aria-label={tr('Nom de la vue')} placeholder={tr('Nom de la vue')} value={name} onChange={(e) => setName(e.target.value)} className="w-48" autoFocus />
          {q.data?.can_share && (
            <label className="flex items-center gap-1">
              <input type="checkbox" checked={shared} onChange={(e) => setShared(e.target.checked)} />
              {tr('Partagée avec tous')}
            </label>
          )}
          <Button size="sm" type="submit" disabled={!name.trim() || add.isPending}>{tr('Enregistrer')}</Button>
          <Button size="sm" variant="ghost" onClick={() => setNaming(false)}>{tr('Annuler')}</Button>
        </form>
      ) : (
        <Button size="sm" variant="ghost" className="max-lg:hidden" onClick={() => setNaming(true)}>{tr('Enregistrer la vue')}</Button>
      )}
      {chosen?.editable && (
        <Button size="sm" variant="ghost" disabled={update.isPending} onClick={() => update.mutate(chosen.id)}>{tr('Mettre à jour')}</Button>
      )}
      {chosen?.shared && (
        <Button size="sm" variant="ghost" disabled={copy.isPending} onClick={() => copy.mutate(chosen.id)}>{tr('Copier pour moi')}</Button>
      )}
      {chosen?.editable && (
        <Button
          size="sm"
          variant="ghost"
          disabled={remove.isPending}
          onClick={async () => {
            if (await askConfirm(tr('Supprimer la vue « {name} » ?', { name: chosen.name }), chosen.shared ? tr('Elle disparaît pour tout le monde.') : tr('Les projets ne changent pas.'))) remove.mutate(chosen.id)
          }}
        >
          {tr('Supprimer')}
        </Button>
      )}
      <Button size="sm" variant="ghost" className="max-lg:hidden" disabled={!projects.length} onClick={() => void excel()}>{tr('Exporter (Excel)')}</Button>
      {budgetShown && <Button size="sm" variant="ghost" className="max-lg:hidden" onClick={() => void budgetXlsx()}>{tr('Exporter le budget (Excel)')}</Button>}
    </div>
  )
}

/** Grille simple d'une vue aux colonnes choisies : une ligne par projet, sous-projets compris */
const SORTABLE: readonly string[] = ['rank', 'name', 'weather', 'progress', 'budget', 'score'] satisfies SortKey[]

export function ViewGrid({ projects, columns: chosen, sort, onSort }: { projects: Project[]; columns: string[]; sort?: Sort; onSort?: (key: SortKey) => void }) {
  const scoring = !useHidden(useMe().data).has('scoring')
  const columns = chosen.filter((k) => k !== 'score' || scoring)
  const table = viewTable(projects, columns)
  const numeric = columnsOf(columns).map((c) => Boolean(c.numeric))
  const ids: (string | null)[] = []
  const walk = (p: Project) => {
    ids.push(p.masked ? null : p.id)
    p.children.forEach(walk)
  }
  projects.forEach(walk)
  return (
    <div role="region" tabIndex={0} aria-label={tr('Projets de la vue, tableau défilant')} className="overflow-x-auto">
      <table className="sl-table w-full border-collapse">
        <caption className="sr-only">{tr('Projets de la vue')}</caption>
        <thead>
          <tr className="text-[length:var(--sl-text-min)] uppercase tracking-wide text-muted">
            {table.columns.map((c, i) => {
              const key = columns[i] as SortKey
              const on = sort?.key === key
              return (
                <th key={c} scope="col" className={cn('border-t border-line px-3 py-2.5 font-normal first:pl-5', numeric[i] ? 'text-right' : 'text-left')}>
                  {onSort && sort && SORTABLE.includes(key) ? (
                    <button type="button" className={cn('inline-flex items-center gap-1 bg-transparent p-0 uppercase tracking-wide text-inherit hover:text-ink', numeric[i] && 'flex-row-reverse')} onClick={() => onSort(key)} title={tr('Trier par {label}', { label: c.toLowerCase() })}>
                      {c}
                      <span aria-hidden="true" className={cn('text-[length:var(--sl-text-small)]', !on && 'invisible')}>{sort.dir === 'asc' ? '↑' : '↓'}</span>
                      {on && <span className="sr-only">{sort.dir === 'asc' ? tr('trié par ordre croissant') : tr('trié par ordre décroissant')}</span>}
                    </button>
                  ) : (
                    c
                  )}
                </th>
              )
            })}
          </tr>
        </thead>
        <tbody>
          {table.rows.map((row, r) => (
            <tr key={r} className="border-t border-line">
              {row.map((v, i) => (
                <td key={i} className={cn('px-3 py-2 first:pl-5', numeric[i] && 'text-right font-data')}>
                  {columns[i] === 'name' && ids[r] ? <a href={projectPath(ids[r]!)} className="sl-link">{v}</a> : (v ?? '')}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
