/**
 * Comités de portefeuille (E4, 0.1.10) et leur dossier (E16) : une instance hors projet qui passe
 * en revue plusieurs projets à une date. Le dossier se calcule à chaque lecture avec les droits de
 * qui le lit : un projet qu'elle ne lit pas reste « Projet non visible », les montants n'y sont
 * que si elle les voit. Excel pour le comité de direction ; « Dossier PDF », fait par le serveur.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { IconCalendarPlus } from '@tabler/icons-react'

import { api, type CommitteeOut } from '../../api'
import { WeatherBadge } from '../../components/WeatherIcon'
import { Badge } from '../../components/ui/Badge'
import { Button, linkButton } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { CodedName, CodeMark } from '../../components/ui/CodeMark'
import { Field, Input, Select } from '../../components/ui/Field'
import { FormGrid, FormShell, mustSucceed } from '../../components/ui/FormShell'
import type { Issue } from '../../lib/apiError'
import { QueryState } from '../../components/ui/QueryState'
import { EmptyState } from '../../components/ui/EmptyState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { RichText } from '../../components/ui/RichText'
import { RichTextEditor } from '../../components/ui/RichTextEditor'
import { Loading } from '../../components/ui/Skeleton'
import { askConfirm } from '../../components/ui/confirm'
import { toast } from '../../components/ui/toast'
import { CommitteePresentation, presentable } from './CommitteePresentation'
import { cn } from '../../lib/cn'
import { decisionsText, planGapLabel, reasonLabel, splitHidden } from '../../lib/committeeLines'
import { download } from '../../lib/download'
import { fileName, stem } from '../../lib/exports'
import { dateLang, day, euros, localToday, pct } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { legacyToHtml, toHtml } from '../../lib/richHtml'
import { pendingTitle } from '../../lib/arbitrations'
import { hashParam } from '../../lib/router'
import { useMe } from '../../lib/session'
import { CompliancePoints, complianceSummary } from './CommitteeCompliance'

const PATH = '#/comites'
/** Comité ouvert : « #/comites?comite=… », ou l'adresse à suivre au téléphone, « #/comites/…?presentation=1 » (0.5.2) */
const committeeId = () => hashParam('comite') ?? /^#\/comites\/([0-9a-f-]{36})/i.exec(window.location.hash)?.[1] ?? null

export function CommitteesPage() {
  const [id, setId] = useState<string | null>(committeeId)
  useEffect(() => {
    const on = () => setId(committeeId())
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return id ? <CommitteeDetail id={id} /> : <CommitteeList />
}

function CommitteeList() {
  const list = useQuery({ queryKey: ['committees'], queryFn: api.committees.list })
  // Le prochain comité d'abord, puis les suivants ; les comités passés après, du plus récent au plus ancien (audit visuel, G17)
  const today = new Date().toISOString().slice(0, 10)
  const ordered = [...(list.data ?? [])].sort((a, b) => {
    const pa = a.held_on < today
    const pb = b.held_on < today
    if (pa !== pb) return pa ? 1 : -1
    return pa ? b.held_on.localeCompare(a.held_on) : a.held_on.localeCompare(b.held_on)
  })
  const me = useMe()
  const [creating, setCreating] = useState(false)
  return (
    <div className="flex flex-col gap-4">
      <ScreenHeader
        title={tr('Comités')}
        note={tr('Comité du numérique, comité de direction, revue de portefeuille : plusieurs projets passés en revue à une date, avec leur dossier.')}
        primary={me.data?.can_arbitrate ? { label: tr('Préparer un comité'), onSelect: () => setCreating(true) } : undefined}
        primaryShort={tr('Préparer')}
        primaryIcon={<IconCalendarPlus size={20} stroke={2} aria-hidden="true" />}
      />
      <QueryState
        query={list}
        fallback={tr('Les comités ne se sont pas chargés.')}
        isEmpty={(rows) => rows.length === 0}
        empty={<EmptyState>{tr('Aucun comité préparé. Un pilote prépare le premier : les projets qui demandent attention y sont inscrits d’office.')}</EmptyState>}
      >
        {() => (
        <Card>
          <ul className="m-0 list-none p-0">
            {ordered.map((c) => (
              <li key={c.id} className="border-t border-line first:border-t-0">
                <a href={`${PATH}?comite=${c.id}`} className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 text-ink no-underline hover:bg-sunken">
                  <span className="flex min-w-0 flex-col">
                    <CodedName code={c.code} name={c.title} fixed className="font-medium" />
                    <span className={cn('text-muted', c.code && 'pl-[calc(var(--sl-code-width)+0.375rem)]')}>
                      {[day(c.held_on), c.location, c.projects > 1 ? tr('{n} projets', { n: c.projects }) : tr('{n} projet', { n: c.projects })].filter(Boolean).join(' · ')}
                    </span>
                  </span>
                  {c.closed && <Badge tone="neutral">{tr('Tenu')}</Badge>}
                </a>
              </li>
            ))}
          </ul>
        </Card>
        )}
      </QueryState>
      <CreateDialog open={creating} onOpenChange={setCreating} />
    </div>
  )
}

function CreateDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const qc = useQueryClient()
  const [form, setForm] = useState({ title: tr('Comité du numérique'), held_on: '', location: '', org_unit_id: '', body_id: '' })
  const meta = useQuery({ queryKey: ['meta'], queryFn: api.meta, enabled: open })
  // Instances de décision (0.5.3) : le champ n'apparaît que si l'option est activée
  const bodies = useQuery({ queryKey: ['bodies'], queryFn: api.bodies.list, enabled: open })
  const save = async () => {
    const c = await api.committees.create({ title: form.title, held_on: form.held_on, location: form.location || null, org_unit_id: form.org_unit_id || null, body_id: form.body_id || null })
    qc.invalidateQueries({ queryKey: ['committees'] })
    window.location.hash = `${PATH}?comite=${c.id}`
  }
  const check = (): Issue[] => {
    const issues: Issue[] = []
    if (!form.title.trim()) issues.push({ field: 'title', text: tr('L’intitulé du comité est à renseigner') })
    if (!form.held_on) issues.push({ field: 'held_on', text: tr('La date du comité est à renseigner') })
    return issues
  }
  return (
    <FormShell
      variant="center"
      open={open}
      onClose={() => onOpenChange(false)}
      title={tr('Nouveau comité')}
      description={tr('Les projets en cours qui demandent attention (météo, date menacée, écart, décision attendue) sont inscrits d’office ; vous ajustez ensuite la liste.')}
      validate={check}
      onSubmit={save}
      submitLabel={tr('Créer le comité')}
    >
      <Field name="title" label={tr('Intitulé')} required>
        {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} maxLength={200} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />}
      </Field>
      <FormGrid>
        <Field name="held_on" label={tr('Date')} required>
          {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="date" lang={dateLang()} value={form.held_on} onChange={(e) => setForm({ ...form, held_on: e.target.value })} />}
        </Field>
        <Field name="location" label={tr('Lieu')}>
          {(id) => <Input id={id} maxLength={200} value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} />}
        </Field>
      </FormGrid>
      {(meta.data?.org_units?.length ?? 0) > 1 && (
        <Field name="org_unit_id" label={meta.data?.unit_label ? tr(meta.data.unit_label) : tr('Direction')} hint={tr('Limite l’inscription d’office aux projets de cette direction ; vous ajustez ensuite la liste.')}>
          {(id, hint) => (
            <Select id={id} aria-describedby={hint} value={form.org_unit_id} onChange={(e) => setForm({ ...form, org_unit_id: e.target.value })}>
              <option value="">{tr('Toute l’organisation')}</option>
              {meta.data?.org_units.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name}
                </option>
              ))}
            </Select>
          )}
        </Field>
      )}
      {(bodies.data ?? []).length > 0 && (
        <Field name="body_id" label={tr('Instance de décision')} hint={tr('Le comité est une séance de cette instance : les arbitrages qui lui sont adressés s’y rendent en son nom.')}>
          {(id, hint) => (
            <Select id={id} aria-describedby={hint} value={form.body_id} onChange={(e) => setForm({ ...form, body_id: e.target.value })}>
              <option value="">{tr('Aucune')}</option>
              {bodies.data?.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </Select>
          )}
        </Field>
      )}
    </FormShell>
  )
}

function CommitteeDetail({ id }: { id: string }) {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['committee', id], queryFn: () => api.committees.get(id) })
  // Ouvert en présentation par l'adresse à suivre au téléphone (0.5.2)
  const [presenting, setPresenting] = useState(() => hashParam('presentation') === '1')
  const [picking, setPicking] = useState(false)
  const [notes, setNotes] = useState<string | null>(null)
  const me = useMe()
  // Le dossier s'imprime en paysage : en portrait, « Facturé » et « Décisions attendues » sortaient
  // de la feuille (contrôle de la 0.1.12). Posé le temps de l'écran seulement.
  useEffect(() => {
    const style = document.createElement('style')
    style.dataset.committeePage = ''
    style.textContent = '@page { size: A4 landscape; margin: 10mm }'
    document.head.appendChild(style)
    return () => style.remove()
  }, [])
  const patch = useMutation({
    mutationFn: (body: Parameters<typeof api.committees.patch>[1]) => api.committees.patch(id, body),
    onSuccess: (c, body) => {
      qc.setQueryData(['committee', id], c)
      qc.invalidateQueries({ queryKey: ['committees'] })
      if (body.notes !== undefined) setNotes(null)
      toast.success(tr('Comité enregistré'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const remove = useMutation({
    mutationFn: () => api.committees.remove(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['committees'] })
      window.location.hash = PATH
    },
    onError: (e: Error) => toast.error(e.message),
  })
  // Chargement, introuvable, refus, panne : l'enveloppe commune (0.7.2)
  if (!query.data)
    return (
      <QueryState query={query} shape="block" fallback={tr('Le comité ne s’est pas chargé.')}>
        {() => null}
      </QueryState>
    )
  const c = query.data
  const xlsx = async () => {
    try {
      // Même nom que le serveur : le titre du comité, puis sa date (N6)
      download(await api.committees.xlsx(id), `${fileName(stem('comite'), c.title || stem('portefeuille'), c.held_on)}.xlsx`)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  // Les décisions attendues des projets lus, à copier dans le compte rendu (N38)
  const decisions = decisionsText(c.lines, (iso) => day(iso, false))
  const copyDecisions = async () => {
    try {
      await navigator.clipboard.writeText(decisions)
      toast.success(tr('Décisions copiées'))
    } catch {
      toast.error(tr('Copie impossible : sélectionnez le texte à la main.'))
    }
  }
  // Décisions inscrites par ce comité, par projet (0.5.3) : à reprendre dans le compte rendu
  const takenText = takenByProject(c.decisions ?? [])
  // Dossier PDF fait par le serveur (N32, 0.3.0) : même contenu que l'écran et le classeur
  const pdf = async () => {
    try {
      download(await api.committees.pdf(id), `${fileName(stem('comite'), c.title || stem('portefeuille'), c.held_on)}.pdf`)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  return (
    <div className="flex flex-col gap-4 print:max-w-none">
      {/* À l'impression : ce qu'est la feuille et d'où elle vient (audit 0.1.10, DSI A3) */}
      <p className="m-0 hidden text-muted print:block">
        {[tr('Dossier de comité'), me.data?.organisations?.find((o) => o.current)?.name, tr('édité le {date}', { date: day(localToday()) })].filter(Boolean).join(' · ')}
      </p>
      {/* Écran de détail (0.7.2, option A) : « Comités › comité » dans la barre ; au téléphone,
          « ‹ Comités » en haut et le titre entier dans la page */}
      <ScreenHeader
        title={c.title}
        titleNode={<CodedName code={c.code} name={c.title} lines={2} />}
        parent={{ href: PATH, label: tr('Comités') }}
        note={[day(c.held_on), c.location, c.body ? tr('séance de {body}', { body: c.body }) : null, c.closed ? tr('tenu') : null].filter(Boolean).join(' · ')}
      />
      {c.frozen_on && (
        <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
          {tr('Dossier figé le {d} : tel qu’à la séance, vu avec vos droits.', { d: day(c.frozen_on) })}
        </p>
      )}
      {/* Sous le titre plutôt que dans la barre du téléphone, qu'elles faisaient déborder (A5) */}
      <div className="flex flex-wrap gap-2 print:hidden">
        {/* Mode présentation (revue du design, 0.1.18) : le dossier projeté, un projet par page */}
        {presentable(c).length > 0 && <Button variant="primary" onClick={() => setPresenting(true)}>{tr('Présenter le dossier')}</Button>}
        <Button variant="secondary" onClick={xlsx}>{tr('Dossier Excel')}</Button>
        <Button variant="secondary" onClick={() => void pdf()}>{tr('Dossier PDF')}</Button>
        {decisions && <Button variant="secondary" onClick={copyDecisions}>{tr('Copier les décisions')}</Button>}
        {/* Convocation (N32) : le comité dans son agenda, avec son lieu */}
        <a href={`/api/committees/${c.id}/ics`} download className={linkButton()}>{tr('Convocation (.ics)')}</a>
        {c.can_edit && <Button variant="secondary" onClick={() => setPicking(true)}>{tr('Projets examinés')}</Button>}
      </div>
      <CommitteePresentation
        committee={c}
        open={presenting}
        onClose={() => {
          setPresenting(false)
          if (hashParam('presentation')) window.history.replaceState(null, '', `${PATH}?comite=${id}`)
        }}
      />
      <Dossier c={c} />
      <Taken c={c} />
      {/* Imprimé seulement s'il a un contenu (audit pilote 0.1.11, M1) */}
      <Card className={c.notes ? undefined : 'print:hidden'}>
        <CardHeader title={tr('Compte rendu et décisions')} />
        <div className="flex flex-col gap-2 border-t border-line px-5 py-3">
          {c.can_edit ? (
            <>
              {(decisions || takenText) && (
                <span className="flex flex-wrap gap-2 print:hidden">
                  {takenText && (
                    <Button variant="secondary" size="sm" onClick={() => setNotes(`${toHtml(notes ?? c.notes ?? '')}${legacyToHtml(`${tr('Décisions prises :')}\n${takenText}`)}`)}>
                      {tr('Insérer les décisions prises')}
                    </Button>
                  )}
                  {decisions && (
                    <Button variant="secondary" size="sm" onClick={() => setNotes(`${toHtml(notes ?? c.notes ?? '')}${legacyToHtml(`${tr('Décisions attendues :')}\n${decisions}`)}`)}>
                      {tr('Insérer les décisions attendues')}
                    </Button>
                  )}
                </span>
              )}
              <div className="print:hidden">
                <RichTextEditor
                  rows={8}
                  aria-label={tr('Compte rendu et décisions')}
                  value={notes ?? c.notes ?? ''}
                  onChange={setNotes}
                  images={{ kind: 'committee', id: c.id }}
                  placeholder={tr('Décisions prises, projets relancés ou suspendus, points renvoyés au prochain comité…')}
                />
              </div>
              {/* Le compte rendu est lu par tous les lecteurs du comité (audit DSI 0.1.10, M2 ; N3) */}
              <p className="m-0 text-[length:var(--sl-text-small)] text-muted print:hidden">
                {tr('Lu par tous ceux qui ouvrent ce comité, y compris des lecteurs qui ne voient pas tous ses projets : n’y citez pas un projet confidentiel.')}
              </p>
              {c.notes && <div className="hidden print:block"><RichText text={c.notes} /></div>}
              <span className="flex flex-wrap gap-2 print:hidden">
                <Button disabled={notes === null || patch.isPending} onClick={() => patch.mutate({ notes: notes ?? '' })}>
                  {tr('Enregistrer')}
                </Button>
                <Button variant="ghost" onClick={() => patch.mutate({ closed: !c.closed, ...(notes === null ? {} : { notes }) })}>
                  {c.closed ? tr('Rouvrir') : tr('Marquer comme tenu')}
                </Button>
                <Button
                  variant="ghost"
                  onClick={async () => {
                    if (await askConfirm(tr('Supprimer ce comité ?'), tr('Son compte rendu disparaît ; les projets ne changent pas.'), tr('Supprimer'))) remove.mutate()
                  }}
                >
                  {tr('Supprimer')}
                </Button>
              </span>
            </>
          ) : (
            c.notes ? <RichText text={c.notes} /> : <p className="m-0 text-muted">{tr('Pas encore de compte rendu.')}</p>
          )}
        </div>
      </Card>
      {c.can_edit && <PickProjects c={c} open={picking} onOpenChange={setPicking} onSave={(ids) => mustSucceed(patch.mutateAsync({ project_ids: ids }).then(() => true, () => false))} />}
    </div>
  )
}

/** Le dossier : une ligne par projet, avec ce que la personne peut lire. */
function Dossier({ c }: { c: CommitteeOut }) {
  const money = c.totals.budget_planned !== null
  const today = localToday()
  const { shown, hidden } = splitHidden(c.lines)
  return (
    <Card className="overflow-hidden">
      <CardHeader
        title={tr('Dossier')}
        count={c.lines.length}
        subtitle={money ? (c.totals.partial ? tr('Montants des projets que vous lisez ; le total est partiel.') : tr('Budget prévu, engagé et facturé de chaque projet.')) : tr('Les montants n’apparaissent qu’à qui les voit.')}
      />
      {complianceSummary(c) && <p className="m-0 border-t border-line px-5 py-2 text-[length:var(--sl-text-small)]">{complianceSummary(c)}</p>}
      {/* Au téléphone, budgets et décisions sont hors écran : le dire (audit pilote, M5) */}
      {/* Au téléphone (audit visuel 0.1.11) : une fiche par projet plutôt qu'un tableau à faire
          défiler, coupé et troué de blancs ; le tableau reste pour l'ordinateur et l'impression */}
      <ul className="m-0 flex list-none flex-col p-0 lg:hidden print:hidden">
        {shown.map((l) => (
          <li key={l.id} className="flex flex-col gap-1 border-t border-line px-4 py-3">
            <span className="flex items-start justify-between gap-2">
              {l.link ? <a href={l.link} className="min-w-0 font-medium text-ink"><CodeMark code={l.code} />{l.name}</a> : <span className="text-muted">{l.name}</span>}
              {l.weather && <WeatherBadge weather={l.weather} />}
            </span>
            <span className="flex flex-wrap gap-x-3 text-[length:var(--sl-text-small)] text-muted">
              {l.progress !== null && <span className="font-data">{pct(l.progress)}</span>}
              {l.end_date && <span>{tr('fin prévue {d}', { d: day(l.end_date) })}</span>}
              {l.forecast_end && <span className="font-semibold text-rough">{tr('au rythme constaté {d}', { d: day(l.forecast_end) })}</span>}
              {l.delta_weeks !== null && l.delta_weeks !== 0 && (
                <span className={l.delta_weeks > 0 ? 'font-semibold text-rough' : undefined}>{planGapLabel(l.delta_weeks)}</span>
              )}
              {l.slip_weeks ? <span>{tr('+{n} sem. depuis le lancement', { n: l.slip_weeks })}</span> : null}
            </span>
            {l.protected_risk && <Badge tone="swell" className="self-start">{tr('Date protégée menacée')}</Badge>}
            {l.worst_risk && <span className="text-[length:var(--sl-text-small)]">{tr('Pire risque ouvert : {r}', { r: l.worst_risk })}</span>}
            {money && l.budget_planned !== null && (
              <span className="font-data text-[length:var(--sl-text-small)] text-muted">
                {tr('Prévu {p} · engagé {e} · facturé {f}', { p: euros(l.budget_planned), e: euros(l.budget_committed ?? 0), f: euros(l.budget_spent ?? 0) })}
              </span>
            )}
            {l.reasons && l.reasons.length > 0 && (
              <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Inscrit : {why}', { why: l.reasons.map(reasonLabel).join(' · ') })}</span>
            )}
            <CompliancePoints line={l} />
            {l.pending.map((p) => (
              <span key={p.id} className="text-[length:var(--sl-text-small)]">
                {pendingTitle(p)}{' '}
                {p.due_date < today ? (
                  <span className="font-semibold text-rough">({tr('échue le {d}', { d: day(p.due_date, false) })})</span>
                ) : (
                  <span className="text-muted">({tr('le {d}', { d: day(p.due_date, false) })})</span>
                )}
                {p.recipient && <span className="block text-muted">{tr('Décision de {who}', { who: p.recipient })}</span>}
              </span>
            ))}
          </li>
        ))}
        {hidden > 0 && (
          <li className="border-t border-line px-4 py-3 text-muted">
            {hidden === 1 ? tr('1 autre projet, que vous ne lisez pas') : tr('{n} autres projets, que vous ne lisez pas', { n: hidden })}
          </li>
        )}
        {money && (
          <li className="border-t border-line-strong px-4 py-3 font-semibold">
            {c.totals.partial ? tr('Total (partiel)') : tr('Total')}
            <span className="block font-data font-normal text-muted">
              {tr('Prévu {p} · engagé {e} · facturé {f}', { p: euros(c.totals.budget_planned), e: euros(c.totals.budget_committed), f: euros(c.totals.budget_spent) })}
            </span>
          </li>
        )}
      </ul>
      <div role="region" tabIndex={0} aria-label={tr('Dossier du comité, tableau défilant')} className="overflow-x-auto max-lg:hidden print:block">
        <table className={money ? 'w-full min-w-[840px] border-collapse text-left' : 'w-full min-w-[600px] border-collapse text-left'}>
          <caption className="sr-only">{tr('Dossier du comité')}</caption>
          <thead className="text-[length:var(--sl-text-small)] text-muted">
            <tr>
              <th className="min-w-[11rem] px-4 py-2 font-medium">{tr('Projet')}</th>
              <th className="px-2 py-2 font-medium">{tr('Météo')}</th>
              <th className="px-2 py-2 font-medium">{tr('Avancement')}</th>
              <th className="min-w-[6.5rem] px-2 py-2 font-medium">{tr('Fin prévue')}</th>
              <th className="px-2 py-2 font-medium">{tr('Écart au plan validé')}</th>
              {money && <th className="px-2 py-2 text-right font-medium">{tr('Prévu')}</th>}
              {money && <th className="px-2 py-2 text-right font-medium">{tr('Engagé')}</th>}
              {money && <th className="px-2 py-2 text-right font-medium">{tr('Facturé')}</th>}
              {/* Assez large pour qu'une question tienne en quelques lignes, à l'écran comme sur une feuille A4 en paysage */}
              <th className="min-w-[14rem] px-4 py-2 font-medium">{tr('Demandé au comité')}</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((l) => (
              <tr key={l.id} className="border-t border-line align-top break-inside-avoid">
                <td className="px-4 py-2">
                  {l.link ? (
                    <a href={l.link} className="font-medium text-ink">
                      <CodeMark code={l.code} fixed />{l.name}
                    </a>
                  ) : (
                    <span className="text-muted">{l.name}</span>
                  )}
                  {l.org_unit && <span className="block text-muted">{l.org_unit}</span>}
                  {/* Pourquoi le projet est inscrit (N38) */}
                  {l.reasons && l.reasons.length > 0 && (
                    <span className="mt-1 block text-[length:var(--sl-text-small)] text-muted">{tr('Inscrit : {why}', { why: l.reasons.map(reasonLabel).join(' · ') })}</span>
                  )}
                  {l.worst_risk && <span className="mt-1 block text-[length:var(--sl-text-small)]">{tr('Pire risque ouvert : {r}', { r: l.worst_risk })}</span>}
                  <CompliancePoints line={l} />
                </td>
                <td className="px-2 py-2 whitespace-nowrap">{l.weather ? <WeatherBadge weather={l.weather} /> : '—'}</td>
                <td className="px-2 py-2 font-data">{l.progress === null ? '—' : pct(l.progress)}</td>
                <td className="px-2 py-2">
                  {l.end_date ? day(l.end_date) : '—'}
                  {/* Fin au rythme constaté (N12) : seulement quand elle dépasse la fin prévue */}
                  {l.forecast_end && <span className="block font-semibold text-rough print:text-ink">{tr('au rythme : {d}', { d: day(l.forecast_end) })}</span>}
                  {l.protected_risk && <Badge tone="swell">{tr('Date protégée menacée')}</Badge>}
                </td>
                {/* L'écart a sa colonne, lisible aussi à l'impression : signe et libellé, pas la seule couleur (N38) */}
                <td className="px-2 py-2">
                  {l.delta_weeks === null ? (
                    <span className="text-muted">—</span>
                  ) : l.delta_weeks === 0 ? (
                    <span className="whitespace-nowrap text-muted">{tr('à l’heure')}</span>
                  ) : (
                    <span className={l.delta_weeks > 0 ? 'font-semibold text-rough print:text-ink' : 'text-muted'}>{planGapLabel(l.delta_weeks)}</span>
                  )}
                  {l.slip_weeks ? <span className="block text-muted">{tr('+{n} sem. depuis le lancement', { n: l.slip_weeks })}</span> : null}
                </td>
                {money && <td className="px-2 py-2 text-right font-data whitespace-nowrap">{l.budget_planned === null ? '—' : euros(l.budget_planned)}</td>}
                {money && <td className="px-2 py-2 text-right font-data whitespace-nowrap">{l.budget_committed === null ? '—' : euros(l.budget_committed)}</td>}
                {money && <td className="px-2 py-2 text-right font-data whitespace-nowrap">{l.budget_spent === null ? '—' : euros(l.budget_spent)}</td>}
                <td className="px-4 py-2">
                  {l.pending.length ? (
                    <ul className="m-0 list-none p-0">
                      {l.pending.map((p) => (
                        <li key={p.id}>
                          {pendingTitle(p)}{' '}
                          {p.due_date < today ? (
                            <span className="font-semibold text-rough">({tr('échue le {d}', { d: day(p.due_date, false) })})</span>
                          ) : (
                            <span className="text-muted">({tr('le {d}', { d: day(p.due_date, false) })})</span>
                          )}
                          {/* À qui revient la décision (audit élus 0.1.11, A9) */}
                          {p.recipient && <span className="block text-muted">{tr('Décision de {who}', { who: p.recipient })}</span>}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <span className="text-muted">—</span>
                  )}
                </td>
              </tr>
            ))}
            {hidden > 0 && (
              <tr className="border-t border-line">
                <td className="px-4 py-2 text-muted" colSpan={money ? 9 : 6}>
                  {hidden === 1 ? tr('1 autre projet, que vous ne lisez pas') : tr('{n} autres projets, que vous ne lisez pas', { n: hidden })}
                </td>
              </tr>
            )}
          </tbody>
          {money && (
            // Imprimé, le total ne se répète pas en bas de chaque page (audit 0.1.18, DSI M2)
            <tfoot className="print:table-row-group">
              <tr className="border-t border-line-strong font-semibold">
                <td className="px-4 py-2" colSpan={5}>
                  {c.totals.partial ? tr('Total (partiel)') : tr('Total')}
                </td>
                <td className="px-2 py-2 text-right font-data whitespace-nowrap">{euros(c.totals.budget_planned)}</td>
                <td className="px-2 py-2 text-right font-data whitespace-nowrap">{euros(c.totals.budget_committed)}</td>
                <td className="px-2 py-2 text-right font-data whitespace-nowrap">{euros(c.totals.budget_spent)}</td>
                <td />
              </tr>
            </tfoot>
          )}
        </table>
      </div>
    </Card>
  )
}

/** Choisir les projets examinés parmi ceux que la personne lit. */
function PickProjects({ c, open, onOpenChange, onSave }: { c: CommitteeOut; open: boolean; onOpenChange: (open: boolean) => void; onSave: (ids: string[]) => Promise<void> }) {
  const projects = useQuery({ queryKey: ['projects'], queryFn: api.projects, enabled: open, staleTime: 30_000 })
  // Ordre du jour (N32) : les projets choisis, dans l'ordre où le comité les examine
  const [order, setOrder] = useState<string[]>([])
  const [search, setSearch] = useState('')
  useEffect(() => {
    if (open) {
      setOrder(c.lines.filter((l) => !l.hidden && !l.masked).map((l) => l.id))
      setSearch('')
    }
  }, [open, c.lines])
  type Node = { id: string; code?: string | null; name: string; masked?: boolean; children?: Node[] }
  const flat = (list: Node[]): { id: string; code?: string | null; name: string }[] => list.flatMap((p) => [...(p.masked ? [] : [{ id: p.id, code: p.code, name: p.name }]), ...flat(p.children ?? [])])
  const all = flat((projects.data ?? []) as unknown as Node[])
  const names = new Map(all.map((p) => [p.id, p.name]))
  const codes = new Map(all.map((p) => [p.id, p.code]))
  const chosen = order.filter((id) => names.has(id))
  const wanted = search.trim().toLowerCase()
  const others = all.filter((p) => !chosen.includes(p.id) && (!wanted || p.name.toLowerCase().includes(wanted)))
  const move = (i: number, by: number) => {
    const next = [...chosen]
    const [item] = next.splice(i, 1)
    next.splice(i + by, 0, item)
    setOrder(next)
  }
  return (
    <FormShell
      variant="center"
      open={open}
      onClose={() => onOpenChange(false)}
      title={tr('Projets examinés')}
      onSubmit={async () => onSave(chosen)}
      submitLabel={tr('Enregistrer l’ordre du jour')}
    >
      {projects.isPending ? (
          <Loading lines={4} />
        ) : (
          <div className="flex flex-col gap-3">
            <h3 className="m-0 text-[length:var(--sl-text)] font-semibold">{tr('Ordre du jour')}</h3>
            {chosen.length === 0 && <p className="m-0 text-muted">{tr('Aucun projet : ajoutez-en ci-dessous.')}</p>}
            <ol className="m-0 flex flex-col gap-1 pl-6">
              {chosen.map((id, i) => (
                <li key={id}>
                  <span className="flex min-h-[var(--sl-target-min)] items-center gap-1">
                    <span className="min-w-0 flex-1"><CodeMark code={codes.get(id)} />{names.get(id)}</span>
                    <Button size="word" variant="ghost" disabled={i === 0} aria-label={tr('Monter « {name} »', { name: names.get(id) ?? '' })} onClick={() => move(i, -1)}>↑</Button>
                    <Button size="word" variant="ghost" disabled={i === chosen.length - 1} aria-label={tr('Descendre « {name} »', { name: names.get(id) ?? '' })} onClick={() => move(i, 1)}>↓</Button>
                    <Button size="word" variant="ghost" aria-label={tr('Retirer « {name} »', { name: names.get(id) ?? '' })} onClick={() => setOrder(chosen.filter((x) => x !== id))}>✕</Button>
                  </span>
                </li>
              ))}
            </ol>
            <h3 className="m-0 text-[length:var(--sl-text)] font-semibold">{tr('Ajouter un projet')}</h3>
            <Input aria-label={tr('Chercher un projet')} placeholder={tr('Chercher un projet')} value={search} onKeyDown={(e) => e.key === 'Enter' && e.preventDefault()} onChange={(e) => setSearch(e.target.value)} />
            <ul className="m-0 flex list-none flex-col gap-1 p-0">
              {others.map((p) => (
                <li key={p.id}>
                  <Button size="word" variant="ghost" className="w-full justify-start whitespace-normal text-left" onClick={() => setOrder([...chosen, p.id])}>
                    <span aria-hidden="true">+</span> <CodeMark code={p.code} />{p.name}
                  </Button>
                </li>
              ))}
            </ul>
          </div>
        )}
    </FormShell>
  )
}


/** « Projet : décision » par ligne, dans l'ordre d'inscription (0.5.3, compte rendu). */
function takenByProject(done: { project: string; text: string }[]): string {
  return done.map((d) => `${d.project} : ${d.text}`).join('\n')
}

/**
 * Décisions prises par le comité (N5 ; règle unique en 0.5.3) : chacune entre au registre du
 * projet dès sa saisie, comme en séance ; « Marquer comme tenu » ne fait que clore le comité. Le
 * registre ne s'efface pas : une décision se corrige en la remplaçant. Qui tient le comité et
 * fait avancer le projet (`can_decide`) en saisit.
 */
function Taken({ c }: { c: CommitteeOut }) {
  const qc = useQueryClient()
  const [draft, setDraft] = useState<Record<string, string>>({})
  const [replacing, setReplacing] = useState<string | null>(null)
  const done = c.decisions ?? []
  const lines = c.lines.filter((l) => !l.hidden && !l.masked && l.can_decide)
  const save = useMutation({
    mutationFn: (body: { project_id: string; text: string; replaces_id?: string | null }) => api.committees.decide(c.id, body),
    onSuccess: (next, body) => {
      qc.setQueryData(['committee', c.id], next)
      setDraft((d) => ({ ...d, [body.replaces_id ?? body.project_id]: '' }))
      setReplacing(null)
      toast.success(body.replaces_id ? tr('Décision remplacée au registre du projet') : tr('Décision inscrite au registre du projet'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const open = !c.closed && lines.length > 0
  if (!open && done.length === 0) return null
  const decidable = new Set(lines.map((l) => l.id))
  const field = (key: string, projectId: string, label: string, replaces?: string) => (
    <form
      className="flex flex-wrap items-end gap-2"
      onSubmit={(e) => {
        e.preventDefault()
        const text = (draft[key] ?? '').trim()
        if (text) save.mutate({ project_id: projectId, text, replaces_id: replaces ?? null })
      }}
    >
      <label id={`taken-label-${key}`} htmlFor={`taken-${key}`} className="sr-only">
        {label}
      </label>
      <Input
        id={`taken-${key}`}
        className="min-w-0 flex-[1_1_16rem]"
        maxLength={2000}
        value={draft[key] ?? ''}
        placeholder={replaces ? tr('Nouvelle décision, qui remplace celle-ci') : tr('Décision prise')}
        onChange={(e) => setDraft((d) => ({ ...d, [key]: e.target.value }))}
      />
      <Button size="sm" type="submit" variant="secondary" aria-describedby={`taken-label-${key}`} disabled={save.isPending || !(draft[key] ?? '').trim()}>
        {replaces ? tr('Remplacer') : tr('Inscrire')}
      </Button>
      {replaces && (
        <Button size="sm" type="button" variant="ghost" onClick={() => setReplacing(null)}>
          {tr('Annuler')}
        </Button>
      )}
    </form>
  )
  return (
    // Rien d'inscrit : le titre ne s'imprime pas seul (audit 0.1.18, DSI M2)
    <Card className={done.length === 0 ? 'print:hidden' : undefined}>
      <CardHeader title={tr('Décisions prises')} subtitle={tr('Chaque décision saisie entre aussitôt au registre de son projet, comme en séance. Le registre ne s’efface pas : une décision se corrige en la remplaçant.')} />
      <ul className="m-0 flex list-none flex-col p-0">
        {done.map((d) => (
          <li key={d.id} className="flex flex-col gap-1 border-t border-line px-5 py-2">
            <a href={`#/projets/${d.project_id}?onglet=gouvernance`} className="font-medium text-ink">
              <CodeMark code={d.project_code} />{d.project}
            </a>
            <span><CodeMark code={d.code} />{d.text}</span>
            {!c.closed &&
              decidable.has(d.project_id) &&
              (replacing === d.id ? (
                field(d.id, d.project_id, tr('Décision qui remplace celle-ci'), d.id)
              ) : (
                <button type="button" className="sl-link self-start print:hidden" onClick={() => setReplacing(d.id)}>
                  {tr('Remplacer')}
                </button>
              ))}
          </li>
        ))}
        {open &&
          lines.map((l) => (
            <li key={l.id} className="flex flex-col gap-1 border-t border-line px-5 py-2 print:hidden">
              <span className="font-medium"><CodeMark code={l.code} />{l.name}</span>
              {field(l.id, l.id, tr('Décision prise pour {name}', { name: l.name }))}
            </li>
          ))}
      </ul>
    </Card>
  )
}
