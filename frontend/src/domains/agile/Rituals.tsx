import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'

import { api, type AgileData, type PokerState, type SprintItem } from '../../api'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { CodedName } from '../../components/ui/CodeMark'
import { askConfirm } from '../../components/ui/confirm'
import { Card, CardHeader } from '../../components/ui/Card'
import { EditableText } from '../../components/ui/Editable'
import { Input, Select } from '../../components/ui/Field'
import { RichText } from '../../components/ui/RichText'
import { Segmented } from '../../components/ui/Tabs'
import { toast } from '../../components/ui/toast'
import { ToggleButton } from '../../components/ui/ToggleButton'
import { backlogOf, retroLabel, reviewSlides } from '../../lib/agile'
import { cn } from '../../lib/cn'
import { download, pagesToPdf, printPalette } from '../../lib/download'
import { fileName } from '../../lib/exports'
import { tr } from '../../lib/i18n'
import { slideSvg, type Slide } from '../../lib/instances'
import { pro, pptxShown } from '../../lib/extensions'
import { ProMark } from '../../components/ui/ProMark'
import { useHidden } from '../../lib/modules'
import { useMe } from '../../lib/session'

export function Rituals({ data, onAccepted }: { data: AgileData; onAccepted: (d: AgileData) => void }) {
  const [tab, setTab] = useState<'review' | 'retro' | 'poker'>('poker')
  const sprints = data.sprints.filter((s) => s.kind === 'sprint' && s.status !== 'planned')
  const [sprintId, setSprintId] = useState(data.current_sprint_id ?? sprints[sprints.length - 1]?.id ?? '')
  const sprint = data.sprints.find((s) => s.id === sprintId) ?? null
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <Segmented
          label={tr('Rituel')}
          value={tab}
          options={[
            ['poker', tr('Planning poker')],
            ['review', tr('Review')],
            ['retro', tr('Rétrospective')],
          ]}
          onChange={setTab}
        />
        {tab !== 'poker' && (
          <span className="w-44">
            <Select aria-label={tr('Sprint du rituel')} value={sprintId} onChange={(e) => setSprintId(e.target.value)}>
              {sprints.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </Select>
          </span>
        )}
      </div>
      {tab === 'poker' && <Poker data={data} onAccepted={onAccepted} />}
      {tab === 'review' && sprint && <Review data={data} sprint={sprint} />}
      {tab === 'retro' && sprint && <Retro data={data} sprint={sprint} onSaved={onAccepted} />}
    </div>
  )
}

function Review({ data, sprint }: { data: AgileData; sprint: SprintItem }) {
  const metrics = useQuery({ queryKey: ['agile-metrics', data.project_id], queryFn: () => api.agile.metrics(data.project_id) })
  const me = useMe().data
  const hidden = useHidden(me)
  const slides = useMemo(() => reviewSlides(sprint, data.stories, data.project, metrics.data?.velocity.average ?? null), [sprint, data, metrics.data])
  const exportAs = async (format: 'pdf' | 'pptx') => {
    try {
      await api.recordExport(format === 'pdf' ? 'support-pdf' : 'support-pptx', data.project_id)
      const palette = printPalette()
      const footer = tr('Review · {name} · {project}', { name: sprint.name, project: data.project })
      const name = fileName('review', data.project, sprint.name)
      if (format === 'pdf') download(await pagesToPdf(slides.map((s, i) => slideSvg(s, palette, i + 1, slides.length, footer)), footer), `${name}.pdf`)
      else if (pro.slidesToPptx) download(await pro.slidesToPptx(slides, palette, footer), `${name}.pptx`)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  return (
    <div className="flex flex-col gap-3">
      {me?.is_member && (
        <div className="flex gap-2">
          <Button size="sm" variant="secondary" onClick={() => void exportAs('pdf')}>{tr('Exporter en PDF')}</Button>
          {pptxShown(hidden) && <Button size="sm" variant="secondary" onClick={() => void exportAs('pptx')}>{tr('Exporter en PowerPoint')}<ProMark className="ml-2" /></Button>}
        </div>
      )}
      <ol className="m-0 grid list-none gap-4 p-0 lg:grid-cols-2">
        {slides.map((s: Slide, i) => (
          <li key={i}>
            <Card className="flex min-h-48 flex-col gap-3 border-l-4 border-l-accent p-5">
              <h3 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{s.title}</h3>
              {s.lead && (
                <div className="grid grid-cols-3 gap-2">
                  {s.lead.map((l) => (
                    <div key={l.label} className="rounded-ui-sm bg-sunken p-2.5">
                      <div className="text-[length:var(--sl-text-min)] text-muted">{l.label}</div>
                      <div className={cn('font-data text-[length:var(--sl-card-title)] font-semibold', l.tone === 'calm' && 'text-calm', l.tone === 'swell' && 'text-swell', l.tone === 'rough' && 'text-rough')}>{l.value}</div>
                    </div>
                  ))}
                </div>
              )}
              {!s.lines.length && s.empty && <p className="m-0 text-muted">{s.empty}</p>}
              <ul className="m-0 flex list-none flex-col gap-1 p-0">
                {s.lines.map((l, j) => (
                  <li key={j} className="flex justify-between gap-2">
                    <span className={cn(l.tone === 'muted' && 'text-muted')}>{l.text}</span>
                    {l.aside && <span className="shrink-0 text-[length:var(--sl-text-small)] text-muted">{l.aside}</span>}
                  </li>
                ))}
              </ul>
            </Card>
          </li>
        ))}
      </ol>
    </div>
  )
}

function Retro({ data, sprint, onSaved }: { data: AgileData; sprint: SprintItem; onSaved: (d: AgileData) => void }) {
  const qc = useQueryClient()
  const list = useQuery({ queryKey: ['retro', sprint.id], queryFn: () => api.agile.retro(sprint.id) })
  const set = (rows: Awaited<ReturnType<typeof api.agile.retro>>) => qc.setQueryData(['retro', sprint.id], rows)
  const run = useMutation({ mutationFn: (fn: () => ReturnType<typeof api.agile.retro>) => fn(), onSuccess: set, onError: (e: Error) => toast.error(e.message) })
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const rows = list.data ?? []
  const carriedTo = data.sprints.find((s) => s.id === sprint.carried_to_id) ?? null
  return (
    <div className="flex flex-col gap-4">
    <div className="grid gap-4 lg:grid-cols-2 2xl:grid-cols-4 [&>*]:min-w-0">
      {(['keep', 'stop', 'start', 'action'] as const).map((col) => (
        <Card key={col} className="flex flex-col">
          <CardHeader title={retroLabel[col]} />
          <ul className="m-0 flex list-none flex-col gap-2 p-3">
            {rows
              .filter((r) => r.column === col)
              .sort((a, b) => b.votes - a.votes)
              .map((r) => (
                <li key={r.id} className="flex flex-col gap-1 rounded-ui-sm border border-line p-2.5">
                  <span>{r.text}</span>
                  <span className="flex items-center justify-between gap-2 text-[length:var(--sl-text-min)] text-muted">
                    {r.author}
                    <span className="flex items-center gap-1">
                      {data.can_contribute && (
                        <ToggleButton variant="tile" pressed={r.voted} onPressedChange={() => run.mutate(() => api.agile.voteRetro(r.id))} className={cn('rounded-full px-2 py-0.5', r.voted ? 'bg-accent text-accent-ink' : 'bg-sunken hover:text-ink')}>
                          ▲ {r.votes}
                        </ToggleButton>
                      )}
                      {!data.can_contribute && <span>▲ {r.votes}</span>}
                      {(r.mine || data.can_edit) && (
                        <button type="button" aria-label={tr('Retirer')} className="px-1 hover:text-ink" onClick={async () => (await askConfirm(tr('Retirer ce point de la rétrospective ?'), r.text, tr('Retirer'))) && run.mutate(() => api.agile.deleteRetro(r.id))}>
                          ×
                        </button>
                      )}
                    </span>
                  </span>
                </li>
              ))}
          </ul>
          {data.can_contribute && (
            <form
              className="mt-auto flex gap-2 border-t border-line p-3"
              onSubmit={(e) => {
                e.preventDefault()
                const t = (drafts[col] ?? '').trim()
                if (t.length < 2) return
                run.mutate(() => api.agile.addRetro(sprint.id, col, t))
                setDrafts((d) => ({ ...d, [col]: '' }))
              }}
            >
              <Input aria-label={tr('Ajouter à {retroLabel}', { retroLabel: retroLabel[col] })} placeholder={tr('Ajouter…')} value={drafts[col] ?? ''} onChange={(e) => setDrafts((d) => ({ ...d, [col]: e.target.value }))} className="min-w-0 flex-1" />
              <Button size="sm" type="submit" variant="secondary">
                +
              </Button>
            </form>
          )}
        </Card>
      ))}
    </div>
    <Card>
      <CardHeader
        title={tr('Conclusion de la rétrospective')}
        subtitle={
          sprint.status === 'closed' && sprint.carried_count !== null
            ? sprint.carried_count === 0
              ? tr('Tout était fini : rien à reporter.')
              : tr('{n} story(s) non finie(s) reportée(s) {where}.', { n: sprint.carried_count, where: carriedTo ? tr('à « {name} »', { name: carriedTo.name }) : tr('en tête du backlog') })
            : undefined
        }
      />
      <div className="px-5 py-4">
        {data.can_edit ? (
          <EditableText label={tr('Conclusion de la rétrospective')} multiline value={sprint.retro_summary ?? ''} placeholder={tr('Ce que l’équipe retient, ce qu’elle change au prochain sprint…')} onSave={(text) => void api.agile.patchSprint(sprint.id, { retro_summary: text }).then(onSaved, (e: Error) => toast.error(e.message))} />
        ) : sprint.retro_summary ? (
          <RichText text={sprint.retro_summary} />
        ) : (
          <p className="m-0 text-muted">{tr('Pas encore de conclusion.')}</p>
        )}
      </div>
    </Card>
    </div>
  )
}

function Poker({ data, onAccepted }: { data: AgileData; onAccepted: (d: AgileData) => void }) {
  const qc = useQueryClient()
  // Séance partagée : chacun voit les votes arriver (interrogation toutes les deux secondes)
  const round = useQuery({ queryKey: ['poker', data.project_id], queryFn: () => api.agile.poker(data.project_id), refetchInterval: 2000 })
  const set = (r: PokerState) => qc.setQueryData(['poker', data.project_id], r)
  const act = useMutation({ mutationFn: (fn: () => Promise<PokerState>) => fn(), onSuccess: set, onError: (e: Error) => toast.error(e.message) })
  const accept = useMutation({
    mutationFn: (v: number) => api.agile.accept((round.data as PokerState).id, v),
    onSuccess: (d) => {
      onAccepted(d)
      qc.setQueryData(['poker', data.project_id], null)
      toast.success(tr('Estimation enregistrée'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const r = round.data
  const toEstimate = backlogOf(data.stories).filter((s) => s.points === null)
  if (!r)
    return (
      <Card className="flex flex-col gap-3 p-5">
        <p className="m-0 text-muted">{tr('Pas de tour en cours. Lancez l\'estimation d\'une story : chaque participant ouvre cette page et vote ; les cartes restent cachées jusqu\'à ce que l\'animateur les retourne.')}</p>
        {data.can_contribute && toEstimate.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {toEstimate.slice(0, 6).map((s) => (
              <Button key={s.id} size="sm" variant="secondary" onClick={() => act.mutate(() => api.agile.startPoker(s.id))}>{tr('Estimer « {title} »', { title: s.title })}</Button>
            ))}
          </div>
        )}
      </Card>
    )
  const values = r.voters.map((v) => v.value).filter((v): v is number => v !== null)
  const spread = values.length ? Math.max(...values) - Math.min(...values) : 0
  const median = values.length ? [...values].sort((a, b) => a - b)[Math.floor((values.length - 1) / 2)] : null
  return (
    <Card className="flex flex-col gap-4 p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="m-0 text-[length:var(--sl-card-title)] font-display-style"><CodedName code={data.stories.find((s) => s.id === r.story_id)?.code} name={r.story} lines={2} /></h2>
        <Badge tone={r.status === 'open' ? 'accent' : 'calm'}>{r.status === 'open' ? tr('Votes en cours') : tr('Cartes retournées')}</Badge>
      </div>
      <ul className="m-0 flex list-none flex-wrap gap-3 p-0" aria-label={tr('Participants')}>
        {r.voters.map((v) => (
          <li key={v.name} className="flex flex-col items-center gap-1">
            <span className={cn('flex h-16 w-12 items-center justify-center rounded-ui-sm border-2 font-data text-[length:var(--sl-card-title)] font-semibold transition-transform duration-300', r.status === 'open' ? 'border-accent bg-accent-soft text-accent' : 'border-line-strong bg-surface')}>
              {r.status === 'open' ? '✓' : v.value}
            </span>
            <span className="text-[length:var(--sl-text-min)] text-muted">{v.name}</span>
          </li>
        ))}
        {!r.voters.length && <li className="text-muted">{tr('Personne n\'a encore voté.')}</li>}
      </ul>
      {r.status === 'open' && data.can_contribute && (
        <div className="flex flex-wrap gap-2" role="group" aria-label={tr('Mon vote')}>
          {data.deck.map((v) => (
            <ToggleButton
              key={v}
              variant="tile"
              pressed={r.my_vote === v}
              onPressedChange={() => act.mutate(() => api.agile.vote(r.id, v))}
              className={cn('h-14 w-11 rounded-ui-sm border font-data text-[length:var(--sl-text)] transition-transform hover:-translate-y-0.5', r.my_vote === v ? 'border-accent bg-accent text-accent-ink' : 'border-line-strong bg-surface')}
            >
              {v}
            </ToggleButton>
          ))}
        </div>
      )}
      {r.status === 'revealed' && (
        <p className="m-0">{tr('Médiane :')}{' '}<strong>{median}</strong>
          {spread > 0 && values.length > 1 && <span className="text-muted">{tr('· écart de {spread} : écoutez le plus haut et le plus bas avant de revoter.', { spread })}</span>}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {r.can_reveal && r.status === 'open' && (
          <Button disabled={!r.voters.length} onClick={() => act.mutate(() => api.agile.reveal(r.id))}>{tr('Retourner les cartes')}</Button>
        )}
        {r.can_reveal && r.status === 'revealed' && (
          <Button variant="secondary" onClick={() => act.mutate(() => api.agile.restart(r.id))}>{tr('Revoter')}</Button>
        )}
        {data.can_edit && r.status === 'revealed' && median !== null && (
          <>
            {[...new Set([median, ...values])].sort((a, b) => a - b).map((v) => (
              <Button key={v} variant={v === median ? 'primary' : 'ghost'} onClick={() => accept.mutate(v)}>{tr('Retenir {v}', { v })}</Button>
            ))}
          </>
        )}
      </div>
    </Card>
  )
}

