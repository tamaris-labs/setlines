import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type LabelItem, type LabelTone, type Labels } from '../api'
import { cn } from '../lib/cn'
import { iconOf, searchIcons } from '../lib/icons'
import { Button } from './ui/Button'
import { ToggleButton } from './ui/ToggleButton'
import { Input } from './ui/Field'
import { FormShell } from './ui/FormShell'
import { toast } from './ui/toast'
import { tr } from '../lib/i18n'

/** Icône facultative d'un projet, d'un thème ou d'une direction ; rien si elle est absente. */
export function EntityIcon({ name, size = 16, className }: { name?: string | null; size?: number; className?: string }) {
  const C = iconOf(name)
  return C ? <C aria-hidden="true" size={size} stroke={1.6} className={cn('shrink-0', className)} /> : null
}

/** Choix d'une icône : recherche en français, grille, « Sans icône ». */
export function IconPicker({ value, label, onPick, disabled }: { value?: string | null; label: string; onPick: (name: string | null) => void; disabled?: boolean }) {
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const found = searchIcons(q)
  const choose = (name: string | null) => {
    onPick(name)
    setOpen(false)
    setQ('')
  }
  return (
    <>
      <button
        type="button"
        disabled={disabled}
        onClick={() => setOpen(true)}
        aria-label={`${label} : ${value ? tr('changer l’icône') : tr('choisir une icône')}`}
        title={value ? tr('Changer l’icône') : tr('Choisir une icône')}
        className="flex h-8 min-w-8 items-center justify-center gap-1.5 rounded-ui-sm border border-dashed border-line px-2 text-muted hover:border-line-strong hover:text-ink disabled:opacity-50"
      >
        {value ? <EntityIcon name={value} size={18} className="text-ink" /> : <span className="text-[length:var(--sl-text-small)]">{tr('Icône')}</span>}
      </button>
      {open && (
        <FormShell
          variant="center"
          dirty={false}
          onClose={() => setOpen(false)}
          title={tr('Icône · {label}', { label })}
          description={tr('Facultative : elle se place avant le nom, sans remplacer la météo ni les pastilles d’état.')}
          extra={<Button variant="ghost" disabled={!value} onClick={() => choose(null)} className="sm:mr-auto">{tr('Sans icône')}</Button>}
        >
          <Input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && e.preventDefault()} placeholder={tr('Chercher : école, eau, réseau, sécurité…')} aria-label={tr('Chercher une icône')} />
          <div role="listbox" aria-label={tr('Icônes')} className="grid grid-cols-6 gap-1.5 sm:grid-cols-8">
            {found.map(([name, C, words]) => (
              <button
                key={name}
                type="button"
                role="option"
                aria-selected={value === name}
                title={words}
                aria-label={words.split(',')[0]}
                onClick={() => choose(name)}
                className={cn('flex aspect-square items-center justify-center rounded-ui-sm border hover:bg-sunken', value === name ? 'border-accent bg-accent-soft text-accent' : 'border-line text-ink')}
              >
                <C aria-hidden="true" size={22} stroke={1.6} />
              </button>
            ))}
          </div>
          {found.length === 0 && <p className="m-0 text-muted">{tr('Aucune icône pour « {q} ».', { q })}</p>}
        </FormShell>
      )}
    </>
  )
}

// --- Étiquettes ---

export const labelsQuery = { queryKey: ['labels'], queryFn: () => api.labels.list(), staleTime: 60_000 }

const TONE: Record<LabelTone, string> = {
  neutral: 'bg-sunken text-ink',
  accent: 'bg-accent-soft text-accent',
  calm: 'bg-calm/12 text-calm',
  swell: 'bg-swell/12 text-swell',
  rough: 'bg-rough/12 text-rough',
}
const TONES: [LabelTone, string][] = [
  ['neutral', tr('Neutre')],
  ['accent', tr('Bleu')],
  ['calm', tr('Vert')],
  ['swell', tr('Orange')],
  ['rough', tr('Rouge')],
]

export function LabelChip({ label, className }: { label: LabelItem; className?: string }) {
  return <span className={cn('inline-flex items-center rounded-full px-2 text-[length:var(--sl-text-min)] leading-5 font-medium whitespace-nowrap', TONE[label.tone], className)}>{label.name}</span>
}

/** Étiquettes d'un élément, dans l'ordre de la liste de l'organisation. */
export function LabelChips({ ids, className }: { ids?: string[] | null; className?: string }) {
  const q = useQuery(labelsQuery)
  if (!ids?.length || !q.data) return null
  const shown = q.data.labels.filter((l) => ids.includes(l.id))
  if (!shown.length) return null
  return (
    <span className={cn('flex flex-wrap gap-1', className)}>
      {shown.map((l) => (
        <LabelChip key={l.id} label={l} />
      ))}
    </span>
  )
}

/** Filtre « Étiquette » des vues de travail (Kanban, backlog, lots). */
export function LabelFilter({ value, onChange, compact = false }: { value: string; onChange: (v: string) => void; /** Au téléphone, le mot « Étiquette » reste aux lecteurs d'écran : le choix prend la place (lot RK). */ compact?: boolean }) {
  const q = useQuery(labelsQuery)
  if (!q.data?.labels.length) return null
  return (
    <label className={cn('flex items-center gap-2 text-muted', compact && 'max-lg:min-w-[9rem] max-lg:flex-[2_1_9rem]')}>
      <span className={cn('text-[length:var(--sl-text-small)]', compact && 'max-lg:sr-only')}>{tr('Étiquette')}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)} className={cn('h-8 rounded-ui-sm border border-line bg-surface px-2 text-ink', compact && 'max-lg:w-full max-lg:min-w-0')}>
        <option value="">{compact ? tr('Toutes les étiquettes') : tr('Toutes')}</option>
        {q.data.labels.map((l) => (
          <option key={l.id} value={l.id}>
            {l.name}
          </option>
        ))}
      </select>
    </label>
  )
}

/**
 * Choix des étiquettes d'un élément : cocher, décocher ; un responsable peut aussi créer une
 * étiquette en tapant son nom. `onSave` reçoit la liste complète.
 */
export function LabelDialog({ title, value, onSave, onClose }: { title: string; value: string[]; onSave?: (ids: string[]) => unknown; onClose: () => void }) {
  const qc = useQueryClient()
  const q = useQuery(labelsQuery)
  const [chosen, setChosen] = useState<string[]>(value)
  const [name, setName] = useState('')
  const [tone, setTone] = useState<LabelTone>('neutral')
  const create = useMutation({
    mutationFn: () => api.labels.create(name.trim(), tone),
    onSuccess: (data: Labels) => {
      qc.setQueryData(['labels'], data)
      const made = data.labels.find((l) => l.name.toLowerCase() === name.trim().toLowerCase())
      if (made) setChosen((c) => [...c, made.id])
      setName('')
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const toggle = (id: string) => setChosen((c) => (c.includes(id) ? c.filter((x) => x !== id) : [...c, id]))
  const data = q.data
  return (
    <FormShell
      variant="center"
      onClose={onClose}
      title={tr('Étiquettes')}
      description={title}
      // Sans onSave (paramétrage) : une étiquette créée est déjà enregistrée, rien à abandonner
      submitLabel={onSave ? tr('Enregistrer les étiquettes') : undefined}
      dirty={onSave ? chosen.length !== value.length || chosen.some((id) => !value.includes(id)) : false}
      onSubmit={onSave ? async () => { await onSave(chosen) } : undefined}
    >
      {data && data.labels.length === 0 && <p className="m-0 text-muted">{data.can_manage ? tr('Aucune étiquette : créez la première ci-dessous.') : tr('Aucune étiquette dans l’organisation pour l’instant ; les responsables les créent.')}</p>}
      <ul className="m-0 flex list-none flex-wrap gap-2 p-0">
        {data?.labels.map((l) => (
          <li key={l.id}>
            <ToggleButton
              variant="tile"
              pressed={chosen.includes(l.id)}
              onPressedChange={() => toggle(l.id)}
              className={cn('rounded-full border-2 p-0.5', chosen.includes(l.id) ? 'border-accent' : 'border-transparent opacity-70 hover:opacity-100')}
            >
              <LabelChip label={l} />
            </ToggleButton>
          </li>
        ))}
      </ul>
      {data?.can_manage && (
        <div className="flex flex-wrap items-center gap-2">
          <Input
            value={name}
            maxLength={40}
            onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => {
              // Entrée crée l'étiquette ; elle n'enregistre pas la fenêtre
              if (e.key !== 'Enter') return
              e.preventDefault()
              if (name.trim() && !create.isPending) create.mutate()
            }}
            placeholder={tr('Nouvelle étiquette')}
            aria-label={tr('Nom de la nouvelle étiquette')}
            className="w-48"
          />
          <select value={tone} onChange={(e) => setTone(e.target.value as LabelTone)} aria-label={tr('Couleur')} className="h-control rounded-ui-sm border border-line bg-surface px-2">
            {TONES.map(([t, l]) => (
              <option key={t} value={t}>
                {l}
              </option>
            ))}
          </select>
          <Button variant="secondary" disabled={!name.trim() || create.isPending} onClick={() => create.mutate()}>{tr('Créer')}</Button>
        </div>
      )}
    </FormShell>
  )
}
