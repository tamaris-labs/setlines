/**
 * « Features et objectifs » d'un incrément (0.6.7, maquette validée § 12.38) : tableau des
 * features (état en texte, « En retard » en gras), objectifs de chaque équipe en grille, clôture
 * avec confirmation, démonstration (jalon du planning) et, en version Pro, la répartition de la
 * capacité. Les comptes ne portent que sur les équipes que la personne voit ; aucune moyenne ni
 * aucun total entre équipes. Au téléphone : features en liste, objectifs repliés par équipe,
 * capacité réservée à l'ordinateur.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Suspense, useEffect, useRef, useState, type FormEvent } from 'react'

import type { ProjectDetail } from '../../api'
import { agileApi, type ContentOut, type FeatureOut, type ObjectiveOut, type TeamObjectivesOut } from '../../api/agile'
import { Button } from '../../components/ui/Button'
import { CodeMark } from '../../components/ui/CodeMark'
import { askConfirm } from '../../components/ui/confirm'
import { Input, Select } from '../../components/ui/Field'
import { Loading } from '../../components/ui/Skeleton'
import { toast } from '../../components/ui/toast'
import { pro } from '../../lib/extensions'
import { day } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { featureMeta, featureStateLabel, objectiveValue, objectiveValueLabel, predictabilityLabel, storiesLabel, teamsLabel } from '../../lib/increment'
import { FeaturePanel } from './FeaturePanel'

const contentKey = (projectId: string, incrementId: string | null) => ['scale-content', projectId, incrementId]

const VALUES = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]

export function IncrementContent({ project: p, incrementId, mobile }: { project: ProjectDetail; incrementId: string; mobile: boolean }) {
  const qc = useQueryClient()
  const key = contentKey(p.id, incrementId)
  const q = useQuery({ queryKey: key, queryFn: () => agileApi.scale.content(p.id, incrementId) })
  const [panel, setPanel] = useState<FeatureOut | 'new' | null>(null)
  const store = (out: ContentOut) => qc.setQueryData(key, out)
  const close = useMutation({
    mutationFn: () => agileApi.scale.close(p.id, incrementId),
    onSuccess: (out) => {
      store(out)
      // La vue « Bilan » apparaît : l'en-tête de l'incrément relit sa clôture
      qc.invalidateQueries({ queryKey: ['scale', p.id] })
      toast.success(tr('Incrément {name} clôturé', { name: out.increment }))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (q.isPending) return <Loading text={tr('Chargement des features…')} />
  if (q.isError) return <p role="alert" className="m-0 text-danger">{q.error.message}</p>
  const c = q.data
  const closed = c.closed_at !== null
  return (
    <div className="flex flex-col gap-5">
      <Demo project={p} content={c} onSaved={store} />
      <section aria-labelledby="inc-features" className="flex flex-col gap-2.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 id="inc-features" className="m-0 text-[length:var(--sl-panel-title)] font-semibold">
            {tr('Features')}{' '}
            <span className="font-normal text-muted">
              {mobile
                ? `· ${c.features.length}`
                : c.enablers
                  ? c.enablers === 1
                    ? tr('· {n} dans cet incrément, dont 1 catalyseur', { n: c.features.length })
                    : tr('· {n} dans cet incrément, dont {e} catalyseurs', { n: c.features.length, e: c.enablers })
                  : tr('· {n} dans cet incrément', { n: c.features.length })}
            </span>
          </h3>
          {c.can_edit && (
            <Button variant="primary" onClick={() => setPanel('new')}>
              {tr('Nouvelle feature')}
            </Button>
          )}
        </div>
        {c.features.length === 0 ? (
          <p className="m-0 text-muted">{tr('Aucune feature dans cet incrément.')}</p>
        ) : mobile ? (
          <ul className="m-0 flex list-none flex-col p-0">
            {c.features.map((f) => (
              <li key={f.id} className="border-b border-line">
                <button type="button" onClick={() => setPanel(f)} className="flex min-h-[var(--sl-target-min)] w-full flex-col gap-0.5 py-2 text-left">
                  <span className="sl-link font-semibold">
                    <CodeMark code={f.code} fixed className="mr-1.5 font-normal" />
                    {f.name}
                  </span>
                  <span className="text-[length:var(--sl-text-small)] text-muted">{featureMeta(f)}</span>
                  <span className={f.state === 'late' ? 'text-[length:var(--sl-text-small)] font-semibold' : 'text-[length:var(--sl-text-small)] text-muted'}>
                    {tr('{state} · {n} stories', { state: featureStateLabel(f.state), n: storiesLabel(f) })}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <FeatureTable content={c} onPick={setPanel} />
        )}
        <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
          {tr('Une feature regroupe des stories de plusieurs équipes ; on la choisit depuis la fiche de la story.')}{' '}
          {tr('Un catalyseur est un travail technique sans valeur directe pour l’usager (architecture, sécurité, exploitation, dette).')}
        </p>
      </section>
      <section aria-labelledby="inc-objectives" className="flex flex-col gap-2.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 id="inc-objectives" className="m-0 text-[length:var(--sl-panel-title)] font-semibold">
            {mobile ? tr('Objectifs par équipe') : tr('Objectifs de l’incrément, par équipe')}
          </h3>
          {c.can_edit && !closed && (
            <Button
              disabled={close.isPending}
              onClick={async () => {
                if (await askConfirm(tr('Clôturer l’incrément {name} ?', { name: c.increment }), tr('La prévisibilité de chaque équipe se calcule et ne bouge plus : les objectifs et leurs valeurs sont figés.'), tr('Clôturer'))) close.mutate()
              }}
            >
              {tr('Clôturer l’incrément…')}
            </Button>
          )}
          {closed && <span className="text-muted">{tr('Clôturé le {date}', { date: day(c.closed_at!.slice(0, 10), false) })}</span>}
        </div>
        {!mobile && (
          <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
            {tr('Chaque équipe écrit ses objectifs en début d’incrément ; le responsable du programme leur donne une valeur de 1 à 10, puis la valeur obtenue à la clôture (inscrite au journal).')}{' '}
            {tr('Prévisibilité = valeur obtenue ÷ valeur prévue des objectifs engagés ; les non engagés comptent seulement au numérateur. Calculée à la clôture, pour les équipes que vous voyez ; aucune moyenne entre équipes.')}
          </p>
        )}
        {c.teams.length === 0 ? (
          <p className="m-0 text-muted">{tr('Aucune équipe de ce programme que vous voyez.')}</p>
        ) : mobile ? (
          <div className="flex flex-col">
            {c.teams.map((t) => (
              <details key={t.id} className="border-b border-line">
                <summary className="flex min-h-[var(--sl-target-min)] cursor-pointer items-center justify-between gap-2 font-semibold">
                  <span>{t.name}</span>
                  <span className="text-[length:var(--sl-text-small)] font-normal text-muted">
                    {t.objectives.length === 1 ? tr('1 objectif') : tr('{n} objectifs', { n: t.objectives.length })} · {tr('Prévisibilité')} {predictabilityLabel(t.predictability)}
                  </span>
                </summary>
                <TeamObjectives project={p} content={c} team={t} onSaved={store} />
              </details>
            ))}
          </div>
        ) : (
          <div className="grid gap-4 [grid-template-columns:repeat(auto-fit,minmax(16rem,1fr))]">
            {c.teams.map((t) => (
              <div key={t.id} className="flex flex-col gap-2 border-t-2 border-ink pt-2.5">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="font-semibold">{t.name}</span>
                  <span>
                    {tr('Prévisibilité')} <strong>{predictabilityLabel(t.predictability)}</strong>
                  </span>
                </div>
                <TeamObjectives project={p} content={c} team={t} onSaved={store} />
              </div>
            ))}
          </div>
        )}
        {mobile && (
          <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
            {tr('Valeur prévue / obtenue ; la prévisibilité se calcule à la clôture.')}
            {pro.CapacitySplitPanel && ` ${tr('La répartition de la capacité reste sur ordinateur et tablette.')}`}
          </p>
        )}
      </section>
      {!mobile && pro.CapacitySplitPanel && (
        <Suspense fallback={null}>
          <pro.CapacitySplitPanel programmeId={p.id} incrementId={incrementId} />
        </Suspense>
      )}
      {panel && <FeaturePanel programme={p} content={c} feature={panel === 'new' ? null : panel} onSaved={store} onClose={() => setPanel(null)} />}
    </div>
  )
}

function FeatureTable({ content: c, onPick }: { content: ContentOut; onPick: (f: FeatureOut) => void }) {
  return (
    <div role="region" tabIndex={0} aria-label={tr('Features, tableau défilant')} className="overflow-x-auto">
      <table className="w-full border-collapse">
        <caption className="sr-only">{tr('Features de l’incrément {name}', { name: c.increment })}</caption>
        <thead>
          <tr className="border-b border-line-strong text-left">
            <th scope="col" className="py-2 pr-2 font-semibold">{tr('Feature')}</th>
            <th scope="col" className="p-2 font-semibold">{tr('Équipes')}</th>
            <th scope="col" className="p-2 font-semibold">{tr('Itération visée')}</th>
            <th scope="col" className="p-2 text-right font-semibold">
              {tr('Stories terminées')}
              <span className="block text-[length:var(--sl-text-min)] font-normal text-muted">{tr('équipes que vous voyez')}</span>
            </th>
            <th scope="col" className="p-2 font-semibold">{tr('État')}</th>
          </tr>
        </thead>
        <tbody>
          {c.features.map((f) => (
            <tr key={f.id} className="border-b border-line">
              <td className="py-2 pr-2">
                <button type="button" onClick={() => onPick(f)} className="sl-link inline-flex min-h-[var(--sl-target-min)] items-center text-left font-semibold">
                  <CodeMark code={f.code} fixed className="mr-1.5 font-normal" />
                  {f.name}
                </button>
                {f.enabler && <span className="block text-[length:var(--sl-text-min)] text-muted">{f.reason ? tr('catalyseur · {why}', { why: f.reason }) : tr('catalyseur')}</span>}
              </td>
              <td className="p-2">{teamsLabel(f)}</td>
              <td className="p-2">{f.iteration ? tr('Itération {n}', { n: f.iteration }) : '—'}</td>
              <td className="p-2 text-right font-data">{storiesLabel(f)}</td>
              <td className={f.state === 'late' ? 'p-2 font-semibold' : 'p-2'}>{featureStateLabel(f.state)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function TeamObjectives({ project: p, content: c, team: t, onSaved }: { project: ProjectDetail; content: ContentOut; team: TeamObjectivesOut; onSaved: (out: ContentOut) => void }) {
  const [adding, setAdding] = useState(false)
  const trigger = useReturnFocus(adding)
  const valuer = c.can_edit && c.closed_at === null
  return (
    <div className="flex flex-col gap-1">
      {t.objectives.length > 0 && (
        <div className="flex justify-between text-[length:var(--sl-text-min)] text-muted">
          <span>{tr('Objectif')}</span>
          <span>{tr('Valeur prévue / obtenue')}</span>
        </div>
      )}
      {t.objectives.map((o) => (
        <ObjectiveRow key={o.id} objective={o} team={t} valuer={valuer} onSaved={onSaved} />
      ))}
      {t.objectives.length === 0 && <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Aucun objectif écrit.')}</p>}
      {t.can_write &&
        (adding ? (
          <ObjectiveForm project={p} content={c} team={t} valuer={valuer} onSaved={onSaved} onDone={() => setAdding(false)} />
        ) : (
          <Button ref={trigger} variant="ghost" className="self-start" onClick={() => setAdding(true)}>
            {tr('Ajouter un objectif')}
          </Button>
        ))}
    </div>
  )
}

/** Rend le focus au bouton qui a ouvert un formulaire en ligne, quand ce formulaire se ferme. */
function useReturnFocus(open: boolean) {
  const ref = useRef<HTMLButtonElement>(null)
  const was = useRef(open)
  useEffect(() => {
    if (was.current && !open) ref.current?.focus()
    was.current = open
  }, [open])
  return ref
}

function ObjectiveRow({ objective: o, team: t, valuer, onSaved }: { objective: ObjectiveOut; team: TeamObjectivesOut; valuer: boolean; onSaved: (out: ContentOut) => void }) {
  const [editing, setEditing] = useState(false)
  const trigger = useReturnFocus(editing)
  const patch = useMutation({
    mutationFn: (body: Partial<ObjectiveOut>) => agileApi.scale.patchObjective(o.id, body),
    onSuccess: (out) => {
      onSaved(out)
      toast.success(tr('Valeur enregistrée'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const value = (v: string) => (v === '' ? null : Number(v))
  if (editing) return <ObjectiveEdit objective={o} team={t} onSaved={onSaved} onDone={() => setEditing(false)} />
  return (
    <div className="flex flex-wrap items-start justify-between gap-2 border-b border-line py-1.5">
      <span className="min-w-0 flex-1">
        {o.text}
        <span className="block text-[length:var(--sl-text-min)] text-muted">{o.committed ? tr('engagé') : tr('non engagé')}</span>
        {t.can_write && (
          <Button ref={trigger} size="sm" variant="ghost" className="-ml-2" aria-label={tr('Modifier l’objectif « {text} »', { text: o.text })} onClick={() => setEditing(true)}>
            {tr('Modifier')}
          </Button>
        )}
      </span>
      {valuer ? (
        <span className="flex items-center gap-1">
          <Select aria-label={tr('Valeur prévue de « {text} » ({team})', { text: o.text, team: t.name })} value={o.planned_value ?? ''} onChange={(e) => patch.mutate({ planned_value: value(e.target.value) })}>
            <option value="">—</option>
            {VALUES.map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </Select>
          <span aria-hidden="true">/</span>
          <Select aria-label={tr('Valeur obtenue de « {text} » ({team})', { text: o.text, team: t.name })} value={o.actual_value ?? ''} onChange={(e) => patch.mutate({ actual_value: value(e.target.value) })}>
            <option value="">—</option>
            {[0, ...VALUES].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </Select>
        </span>
      ) : (
        <span className="whitespace-nowrap font-data">
          <span aria-hidden="true">{objectiveValue(o)}</span>
          <span className="sr-only">{objectiveValueLabel(o)}</span>
        </span>
      )}
    </div>
  )
}

/** Corriger un objectif (texte, engagé) ou le retirer, tant que l'incrément est ouvert. */
function ObjectiveEdit({ objective: o, team: t, onSaved, onDone }: { objective: ObjectiveOut; team: TeamObjectivesOut; onSaved: (out: ContentOut) => void; onDone: () => void }) {
  const [text, setText] = useState(o.text)
  const [committed, setCommitted] = useState(o.committed)
  const done = (msg: string) => (out: ContentOut) => {
    onSaved(out)
    toast.success(msg)
    onDone()
  }
  const save = useMutation({
    mutationFn: () => agileApi.scale.patchObjective(o.id, { text: text.trim(), committed }),
    onSuccess: done(tr('Objectif enregistré')),
    onError: (e: Error) => toast.error(e.message),
  })
  const remove = useMutation({
    mutationFn: () => agileApi.scale.deleteObjective(o.id),
    onSuccess: done(tr('Objectif retiré')),
    onError: (e: Error) => toast.error(e.message),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (text.trim().length >= 3) save.mutate()
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-2 rounded-ui-sm border border-line p-2.5">
      <Input aria-label={tr('Objectif de {team}', { team: t.name })} aria-describedby={`objective-edit-hint-${o.id}`} maxLength={300} value={text} onChange={(e) => setText(e.target.value)} autoFocus />
      <p id={`objective-edit-hint-${o.id}`} className="m-0 text-[length:var(--sl-text-min)] text-muted">
        {tr('3 caractères au moins')}
      </p>
      <label className="flex min-h-[var(--sl-target-min)] items-center gap-2">
        <input type="checkbox" checked={committed} onChange={(e) => setCommitted(e.target.checked)} />
        {tr('Engagé')}
      </label>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="sm" variant="primary" disabled={text.trim().length < 3 || save.isPending}>
          {tr('Enregistrer l’objectif')}
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onDone}>
          {tr('Annuler')}
        </Button>
        <Button
          type="button"
          size="sm"
          variant="ghost"
          disabled={remove.isPending}
          onClick={async () => {
            if (await askConfirm(tr('Retirer l’objectif « {text} » ?', { text: o.text }), tr('Il disparaît des objectifs de {team} ; le retrait est inscrit au journal.', { team: t.name }), tr('Retirer'))) remove.mutate()
          }}
        >
          {tr('Supprimer…')}
        </Button>
      </div>
    </form>
  )
}

function ObjectiveForm({ project: p, content: c, team: t, valuer, onSaved, onDone }: { project: ProjectDetail; content: ContentOut; team: TeamObjectivesOut; valuer: boolean; onSaved: (out: ContentOut) => void; onDone: () => void }) {
  const [text, setText] = useState('')
  const [committed, setCommitted] = useState(true)
  const [planned, setPlanned] = useState('')
  const add = useMutation({
    mutationFn: () => agileApi.scale.addObjective(p.id, c.increment_id, { team_id: t.id, text: text.trim(), committed, planned_value: valuer && planned ? Number(planned) : null }),
    onSuccess: (out) => {
      onSaved(out)
      onDone()
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (text.trim().length >= 3) add.mutate()
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-2 rounded-ui-sm border border-line p-2.5">
      <Input aria-label={tr('Objectif de {team}', { team: t.name })} aria-describedby={`objective-hint-${t.id}`} placeholder={tr('Ce que l’équipe vise dans l’incrément')} maxLength={300} value={text} onChange={(e) => setText(e.target.value)} autoFocus />
      <p id={`objective-hint-${t.id}`} className="m-0 text-[length:var(--sl-text-min)] text-muted">
        {tr('3 caractères au moins')}
      </p>
      <label className="flex min-h-[var(--sl-target-min)] items-center gap-2">
        <input type="checkbox" checked={committed} onChange={(e) => setCommitted(e.target.checked)} />
        {tr('Engagé')}
      </label>
      {valuer && (
        <Select aria-label={tr('Valeur prévue')} value={planned} onChange={(e) => setPlanned(e.target.value)}>
          <option value="">{tr('Valeur prévue : plus tard')}</option>
          {VALUES.map((n) => (
            <option key={n} value={n}>
              {tr('Valeur prévue : {n}', { n })}
            </option>
          ))}
        </Select>
      )}
      <div className="flex gap-2">
        <Button type="submit" size="sm" variant="primary" disabled={text.trim().length < 3 || add.isPending}>
          {tr('Ajouter l’objectif')}
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onDone}>
          {tr('Annuler')}
        </Button>
      </div>
    </form>
  )
}

/** Démonstration de fin d'incrément : un jalon du planning du programme */
function Demo({ project: p, content: c, onSaved }: { project: ProjectDetail; content: ContentOut; onSaved: (out: ContentOut) => void }) {
  const [editing, setEditing] = useState(false)
  const trigger = useReturnFocus(editing)
  const [value, setValue] = useState(c.demo?.day ?? '')
  const save = useMutation({
    mutationFn: (dayValue: string | null) => agileApi.scale.demo(p.id, c.increment_id, dayValue),
    onSuccess: (out) => {
      onSaved(out)
      setEditing(false)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (editing) {
    return (
      <form
        className="flex flex-wrap items-center gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          save.mutate(value || null)
        }}
      >
        <label className="flex items-center gap-2">
          {tr('Démonstration le')}
          <Input type="date" min={c.start_date} max={c.end_date} value={value} onChange={(e) => setValue(e.target.value)} autoFocus />
        </label>
        <Button type="submit" size="sm" variant="primary" disabled={save.isPending}>
          {tr('Enregistrer la date')}
        </Button>
        {c.demo && (
          <Button type="button" size="sm" variant="ghost" onClick={() => save.mutate(null)}>
            {tr('Retirer')}
          </Button>
        )}
        <Button type="button" size="sm" variant="ghost" onClick={() => setEditing(false)}>
          {tr('Annuler')}
        </Button>
      </form>
    )
  }
  return (
    <p className="m-0 flex flex-wrap items-center gap-x-2 text-muted">
      {c.demo ? tr('Démonstration le {date} (jalon du planning)', { date: day(c.demo.day, false) }) : tr('Pas encore de démonstration prévue.')}
      {c.can_edit && (
        <Button ref={trigger} size="sm" variant="ghost" onClick={() => setEditing(true)}>
          {c.demo ? tr('Déplacer') : tr('Prévoir la démonstration')}
        </Button>
      )}
    </p>
  )
}
