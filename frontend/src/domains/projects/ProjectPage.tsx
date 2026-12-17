import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Suspense, lazy, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'

import { api, type Access, type Milestone, type MilestoneKind, type ProjectDetail, type ProjectPatch } from '../../api'
import { AccessDenied } from '../../components/AccessDenied'
import { askConfirm, askReason, askTyped } from '../../components/ui/confirm'
import { askLaunch } from '../../components/LaunchDialog'
import { canReadCompliance } from '../../lib/complianceAccess'
import { ProjectSheet } from './ProjectSheet'
import { IncrementsTab } from './IncrementsTab'
import { ProgrammeOutlook } from './ProgrammeOutlook'
import { ProjectMenu } from './ScaleSettings'
import { AddToProgramme } from './AddToProgramme'
import { ProjectCodeCard } from '../../components/ProjectCodeCard'
import { changeAsk, changeWeight } from '../../lib/coherence'
import { Badge } from '../../components/ui/Badge'
import { CodedName, CodeMark } from '../../components/ui/CodeMark'
import { EmptyState } from '../../components/ui/EmptyState'
import { Button, SectionAction } from '../../components/ui/Button'
import { MyTasksPanel } from './MyTasksPanel'
import { QuestionGroup } from '../../components/QuestionGroup'
import { Card } from '../../components/ui/Card'
import { EditableDate, EditableNumber, EditableText } from '../../components/ui/Editable'
import { Input, Select } from '../../components/ui/Field'
import { WeatherBadge, WeatherIcon } from '../../components/WeatherIcon'
import { CrewPanel } from './CrewPanel'
import { DiscussButton } from '../../components/DiscussButton'
import { BudgetPanel, budgetQuery, ProgrammeBudgetPanel } from './BudgetPanel'
import { ChannelsPanel } from '../../components/ChannelsPanel'
import { StoragePanel } from './StoragePanel'
import { ThreadPanel } from '../../components/ThreadPanel'
import { InstancesPanel } from './InstancesPanel'
import { ArbitrationsPanel } from '../../components/ArbitrationsPanel'
import { ProjectionPanel } from './ProjectionPanel'
import { ProjectOverview } from './ProjectOverview'
import { CurrentSprint } from './CurrentSprint'
import { PointButton } from './PointButton'
import { targetsOf } from '../../lib/hashTarget'
import { hasSettings, ProjectSubHead, projectTabs } from '../../components/ProjectTabs'
import { tabFromHash } from '../../lib/places'
import { ProjectTimePanel } from './ProjectTimePanel'
import { ClientPanel } from './ClientPanel'
import { DependenciesPanel } from './DependenciesPanel'
import { BenefitsPanel } from '../../components/BenefitsPanel'
import { TrashPanel } from './TrashPanel'
import { RisksPanel } from '../../components/RisksPanel'
import { accountLabel, visibilityLabel, visibilityMeaning } from '../../lib/access'
import { quietSentence, toHandle, withoutNews } from '../../lib/attention'
import { ProjectDefaultAction } from './ProjectDefaultAction'
import { cn } from '../../lib/cn'
import { dateTime, day, daysBetween, euros, localToday, pct } from '../../lib/format'
import { consolidatedWeather, expectedOfProgramme, leaves, preparing, totalBudget, totalCommitted, weightedProgress } from '../../lib/portfolio'
import { hashParam, planPath, projectPath, settingsPath } from '../../lib/router'
import { useSubView } from '../../lib/useSubView'
import { askedGovernanceView, GOVERNANCE_VIEW_IDS, governanceBase, governanceViews, type GovernanceView } from '../../lib/projectViews'
import { Segmented } from '../../components/ui/Tabs'
import { useProject } from './useProject'
import { dayGap, movedFromReference, signedDays } from '../../lib/reference'
import { expectedProgress, plannedToDate } from '../../lib/expected'
import { LockIcon } from '../portfolio/PortfolioPage'
import { useDevLinksShown } from '../../lib/connectors'
import { useHidden } from '../../lib/modules'
import { ProjectTeamsPanel } from '../../components/TeamDemand'
import { useMe } from '../../lib/session'
import { ContextTrail } from '../../components/ContextTrail'
import { ProjectDossierButton, ProjectSheetButton } from './ProjectSheetButton'
import { MobileDetails, MobileSynthesis } from './MobileSynthesis'
import { ProjectEssentials } from './ProjectEssentials'
import { useMobile } from '../../lib/breakpoint'
import { QueryState } from '../../components/ui/QueryState'
import { tr } from '../../lib/i18n'
import { NEWS_EVENT, requestNews, WeatherField } from './WeatherField'

// Conformité chargée seulement si le module est ouvert (1.0.6)
const ComplianceBlock = lazy(() => import('./ComplianceBlock').then((m) => ({ default: m.ComplianceBlock })))

const milestoneKinds = [
  ['internal', tr('Interne')],
  ['contractual', tr('Contractuel')],
  ['regulatory', tr('Réglementaire')],
] as const
const kindLabel = { program: tr('Programme'), project: tr('Projet'), subproject: tr('Sous-projet') } as const


function Panel({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <Card className="flex flex-col">
      <div className="flex items-center justify-between gap-3 border-b border-line px-5 py-3">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{title}</h2>
        {action}
      </div>
      <div className="flex flex-col">{children}</div>
    </Card>
  )
}

/** Une propriété de la fiche : son libellé en gris, sa valeur en encre (revue du design, 0.1.18). */
function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col">
      <dt className="text-[length:var(--sl-text-min)] text-muted">{label}</dt>
      <dd className="m-0 font-medium">{children}</dd>
    </div>
  )
}

function Stat({ label, children, note }: { label: string; children: ReactNode; note?: ReactNode }) {
  return (
    <div className="sl-metric">
      <div className="sl-metric-value">{children}</div>
      <span className="sl-metric-label">{label}</span>
      {note && <div className="sl-metric-note">{note}</div>}
    </div>
  )
}

/**
 * Météo de la fiche en lecture, avec « Modifier » pour qui peut la déclarer (#307, point 5) :
 * le sélecteur ne s'ouvre qu'à la demande et se referme une fois la météo choisie.
 */
function MilestoneRow({ m, actions, access }: { m: Milestone; actions: ReturnType<typeof useProject>; access: Access }) {
  const late = m.late
  const edit = access.can_edit
  const slipped = m.protected && m.planned_date !== m.due_date
  // Jalon de la référence d'un projet lancé (rc.27, option C) : déplacé avec un motif, écart affiché
  const refDate = actions.query.data?.reference?.milestones?.[m.id]?.date
  const refGap = dayGap(refDate, m.due_date)
  const move = async (due_date: string) => {
    let reason: string | null | undefined
    if (refDate && due_date !== m.due_date) {
      reason = await askReason(
        tr('Écart à la référence'),
        tr('Ce jalon fait partie de la référence du projet lancé. Le motif figure au journal, avec l’écart.'),
        tr('Enregistrer'),
      )
      if (reason === null) return
    }
    actions.run(() => api.milestone.patch(m.id, reason ? { due_date, reason } : { due_date }))
  }
  return (
    <div className="grid grid-cols-[22px_minmax(0,1fr)_auto_auto] items-center gap-3 border-t border-line px-5 py-2 first:border-t-0">
      <input
        type="checkbox"
        aria-label={`${m.name} atteint`}
        checked={m.done}
        disabled={!(edit || access.can_check_milestones)}
        onChange={() => actions.run(() => api.milestone.patch(m.id, { done: !m.done }), m.done ? undefined : tr('Jalon atteint : {name}', { name: m.name }), () => api.milestone.patch(m.id, { done: m.done }))}
        className="h-4 w-4 accent-[var(--sl-accent)]"
      />
      <div className="flex min-w-0 flex-wrap items-baseline gap-x-2">
        <CodeMark code={m.code} />
        <EditableText
          label={tr('Nom du jalon')}
          value={m.name}
          className={cn(m.done && 'text-muted line-through')}
          disabled={!edit}
          onSave={(name) => name && actions.run(() => api.milestone.patch(m.id, { name }))}
        />
        {m.protected && <Badge tone={late ? 'rough' : 'swell'}>{late ? tr('Date protégée menacée') : tr('Date protégée')}</Badge>}
        {m.overdue && !m.done && <Badge tone="rough">{tr('Non atteint · date passée')}</Badge>}
        {/* Risques (rc.10) : risques ouverts qui menacent ce jalon */}
        {!m.done && (m.open_risks ?? 0) > 0 && (
          <a href={`${projectPath(actions.query.data!.id)}?onglet=risques`} className="text-[length:var(--sl-text-small)] text-rough hover:underline">{tr('{open_risks} risque{v} ouvert{v2}', { open_risks: m.open_risks, v: (m.open_risks ?? 0) > 1 ? 's' : '', v2: (m.open_risks ?? 0) > 1 ? 's' : '' })}</a>
        )}
        {slipped && (
          <span className={cn('text-[length:var(--sl-text-small)]', late ? 'text-rough' : 'text-muted')} title={tr('Date issue du planning')}>{tr('prévu le {day}', { day: day(m.planned_date) })}{late && ` (+${daysBetween(m.due_date, m.planned_date)} j)`}
          </span>
        )}
        {refGap !== null && (
          <span className={cn('text-[length:var(--sl-text-small)]', refGap > 0 ? 'text-rough' : 'text-muted')}>
            {tr('référence le {day} ({gap})', { day: day(refDate), gap: signedDays(refGap) })}
          </span>
        )}
      </div>
      <EditableDate
        label={tr('Date de {name}', { name: m.name })}
        value={m.due_date}
        display={<span className="whitespace-nowrap font-data text-muted" title={m.protected ? tr('Date due (protégée)') : undefined}>{day(m.due_date)}</span>}
        disabled={!edit}
        onSave={(due_date) => due_date && move(due_date)}
      />
      {edit ? (
      <Button
        size="sm"
        variant="ghost"
        aria-label={tr('Supprimer le jalon {name}', { name: m.name })}
        onClick={() =>
          actions.run(() => api.milestone.remove(m.id), tr('Jalon supprimé : {name}', { name: m.name }), () =>
            api.project.addMilestone(projectIdOf(actions), { name: m.name, due_date: m.due_date, kind: m.kind }),
          )
        }
      >
        ×
      </Button>
      ) : (
        <span />
      )}
    </div>
  )
}

const projectIdOf = (actions: ReturnType<typeof useProject>) => actions.query.data!.id

function AddMilestone({ actions }: { actions: ReturnType<typeof useProject> }) {
  // Revue du design (0.1.18, règle 9) : le formulaire s'ouvre à la demande, l'écran reste une lecture
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [date, setDate] = useState('')
  const [kind, setKind] = useState<MilestoneKind>('internal')
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (name.trim().length < 2 || !date) return
    actions.run(() => api.project.addMilestone(projectIdOf(actions), { name: name.trim(), due_date: date, kind }), tr('Jalon ajouté : {trim}', { trim: name.trim() }))
    setName('')
    setDate('')
  }
  if (!open)
    return (
      <div className="border-t border-line px-5 py-1.5">
        <SectionAction word={tr('Jalon')} full={tr('Ajouter un jalon')} onClick={() => setOpen(true)} />
      </div>
    )
  return (
    <form onSubmit={submit} className="flex flex-wrap items-center gap-2 border-t border-line bg-sunken/40 px-5 py-3">
      <Input aria-label={tr('Nom du nouveau jalon')} placeholder={tr('Nouveau jalon')} value={name} onChange={(e) => setName(e.target.value)} className="min-w-40 flex-1" />
      <Input aria-label={tr('Date du nouveau jalon')} type="date" value={date} onChange={(e) => setDate(e.target.value)} className="w-auto" />
      <Select aria-label={tr('Nature du jalon')} value={kind} onChange={(e) => setKind(e.target.value as MilestoneKind)} className="w-auto">
        {milestoneKinds.map(([v, t]) => (
          <option key={v} value={v}>
            {t}
          </option>
        ))}
      </Select>
      <Button type="submit" size="sm" variant="primary" disabled={name.trim().length < 2 || !date}>{tr('Ajouter le jalon')}</Button>
      <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>{tr('Fermer')}</Button>
    </form>
  )
}

/**
 * « À traiter » : ce qui, dans le projet, attend une décision ou une mise à jour. Calculé à
 * partir de la fiche, dans les droits de la personne (les risques seulement si elle les voit).
 */
function ToHandle({ project: p }: { project: ProjectDetail }) {
  // Actions échues, arbitrages, jalons, risques : tout vient de la même réponse que la fiche,
  // aucun état « rien » ne s'affiche avant elle (audit du 30 octobre, A03)
  const items = toHandle(p, localToday())
  return (
    <Panel title={tr('À traiter')} action={<span className="text-muted">{items.length ? `${items.length} point${items.length > 1 ? 's' : ''}` : tr('aucun point')}</span>}>
      {items.length === 0 && <p className="m-0 px-5 py-4 text-muted">{quietSentence(p)}</p>}
      {/* Revue du design (0.1.18, règle 5) : une ligne, un titre, deux précisions, la date près du titre ;
          toute la ligne ouvre l'élément */}
      {items.map((i) => (
        <a key={i.key} href={i.href} title={i.link} className="flex flex-col gap-0.5 border-t border-line px-5 py-2.5 text-ink no-underline first:border-t-0 hover:bg-sunken/60">
          <span className="flex items-baseline justify-between gap-3">
            <strong className={cn('text-[length:var(--sl-text-small)] font-semibold', i.tone === 'rough' ? 'text-rough' : 'text-swell')}>{i.what}</strong>
            {i.when && <span className={cn('whitespace-nowrap font-data text-[length:var(--sl-text-small)]', i.late ? 'font-semibold text-rough' : 'text-muted')}>{i.when}</span>}
          </span>
          <CodedName code={i.code} name={i.title} fixed lines={2} className="font-medium" />
          {(i.meta.length > 0 || i.project) && <span className="text-[length:var(--sl-text-small)] text-muted">{i.meta.join(' · ')}{i.project && <>{i.meta.length > 0 && ' · '}<CodeMark code={i.project.code} />{i.project.name}</>}</span>}
        </a>
      ))}
    </Panel>
  )
}

/** Ouvrir l'onglet Échanges lit ses messages : le compteur de l'onglet retombe (rc.17). */
function MarkExchangesRead({ projectId, ids }: { projectId: string; ids: string[] }) {
  const qc = useQueryClient()
  const key = ids.join()
  useEffect(() => {
    if (!key) return
    void api.notifications.read(key.split(',')).then((n) => {
      qc.setQueryData(['notifications'], n)
      qc.invalidateQueries({ queryKey: ['project', projectId] })
      qc.invalidateQueries({ queryKey: ['exchanges'] })
    })
  }, [key, projectId, qc])
  return null
}

const FIGURES_KEY = 'sl-project-figures-open'
/** Choix gardé du relevé : ouvert, fermé, ou jamais fait (null) */
const figuresStored = (): boolean | null => {
  try {
    const v = window.localStorage.getItem(FIGURES_KEY)
    return v === null ? null : v === '1'
  } catch {
    return null
  }
}

const SHEET_KEY = 'sl-project-sheet-open'
const sheetStored = () => {
  try {
    return window.localStorage.getItem(SHEET_KEY) === '1'
  } catch {
    return false
  }
}

/**
 * « Fiche complète » (revue du design, 0.1.18, synthèse C ; nommée ainsi partout en 0.9.3, retour du
 * propriétaire du 07/12, une seule « synthèse » sur la fiche) : sous le haut de la synthèse, la fiche
 * détaillée et toute sa saisie (objectif, chiffres, jalons, projection, bénéfices, équipes,
 * activité), repliée par défaut. Le choix se garde dans le navigateur ; elle s'ouvre d'elle-même
 * pour un projet en préparation, pour « Donner des nouvelles » et pour une adresse qui désigne un
 * élément. Au téléphone, le même nom sur le repli de `MobileDetails`.
 */
function SheetFold({ mobile, startOpen, summary, children }: { mobile: boolean; startOpen: boolean; summary: ReactNode; children: ReactNode }) {
  const [open, setOpen] = useState(() => startOpen || sheetStored() || targetsOf(window.location.hash).length > 0)
  useEffect(() => {
    const show = () => setOpen(true)
    const follow = () => targetsOf(window.location.hash).length > 0 && setOpen(true)
    window.addEventListener(NEWS_EVENT, show)
    window.addEventListener('hashchange', follow)
    return () => {
      window.removeEventListener(NEWS_EVENT, show)
      window.removeEventListener('hashchange', follow)
    }
  }, [])
  // Au téléphone, fermé par défaut comme avant (le choix gardé vaut pour l'ordinateur) ; ouvert vers un élément visé
  if (mobile) return <MobileDetails mobile open={startOpen || targetsOf(window.location.hash).length > 0}>{children}</MobileDetails>
  const toggle = () =>
    setOpen((v) => {
      try {
        window.localStorage.setItem(SHEET_KEY, v ? '0' : '1')
      } catch {
        // stockage indisponible : le choix vaut pour la visite
      }
      return !v
    })
  return (
    <section aria-label={tr('Fiche complète')} className="sl-group flex flex-col gap-6">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h2 className="m-0">
          <button type="button" aria-expanded={open} onClick={toggle} className="sl-group-title flex min-h-[var(--sl-target-min)] items-center gap-2 bg-transparent p-0 font-semibold text-muted hover:text-ink">
            <span aria-hidden="true" className={cn('inline-block transition-transform', open ? 'rotate-90' : '')}>
              ›
            </span>
            {tr('Fiche complète')}
          </button>
        </h2>
        <p className="m-0 text-muted">{summary}</p>
      </div>
      {open && children}
    </section>
  )
}

export function ProjectPage({ id }: { id: string }) {
  const actions = useProject(id)
  const { query, activity, save: saveRaw } = actions
  const meta = useQuery({ queryKey: ['meta'], queryFn: api.meta })
  const p = query.data
  const withBudget = Boolean(p && p.access.can_see_amounts && !p.access.vendor_view && !p.children.length)
  const budget = useQuery({ ...budgetQuery(id), enabled: withBudget })
  // Fonctions de l'organisation (lot V) : un module masqué quitte les onglets et les panneaux
  const me = useMe().data
  const hidden = useHidden(me)
  const devLinks = useDevLinksShown()
  // Sans gestion de projets (lot EA) : la fiche se suffit, aucun renvoi vers le planning détaillé
  const planning = !hidden.has('planning')
  const [myTasks, setMyTasks] = useState(false)
  // Relevé des chiffres (A3, 0.8.5) : replié à toute largeur, puisque le haut de la synthèse les dit
  // déjà ; il s'ouvre pour les modifier, et de lui-même pour « Donner la météo ». Le choix se garde,
  // pour tous les projets, comme celui de « Fiche complète ».
  const [figuresChoice, setFiguresRaw] = useState(figuresStored)
  const setFigures = (open: boolean) => {
    setFiguresRaw(open)
    try {
      window.localStorage.setItem(FIGURES_KEY, open ? '1' : '0')
    } catch {
      // stockage indisponible : le choix vaut pour la visite
    }
  }
  // Sans choix fait, un projet en préparation l'ouvre à qui le monte : on y saisit dates et budget
  const figures = figuresChoice ?? Boolean(p && p.status === 'draft' && p.access.can_edit)
  useEffect(() => {
    const show = () => setFiguresRaw(true)
    window.addEventListener(NEWS_EVENT, show)
    return () => window.removeEventListener(NEWS_EVENT, show)
  }, [])
  // Ouvert par son bouton, le relevé prend le focus : le bouton disparaît (panel 0.8.2) ; refermé par
  // « Réduire », le focus revient au bouton qui l'ouvre
  const figuresRef = useRef<HTMLElement>(null)
  const figuresToggle = useRef<HTMLButtonElement>(null)
  const figuresFocus = useRef<'region' | 'button' | null>(null)
  useEffect(() => {
    const target = figuresFocus.current === 'region' ? figuresRef.current : figuresFocus.current === 'button' ? figuresToggle.current : null
    figuresFocus.current = null
    target?.focus()
  }, [figures])
  // Référent métier (D10) : « Mettre à jour mes tâches » seulement s'il a une tâche ici
  const referent = Boolean(p?.access.business_referent)
  const mine = useQuery({ queryKey: ['me', 'work'], queryFn: api.work.mine, enabled: referent })
  // Même lecture que le bloc Projection (même clé, une seule requête) : un seul « prévu à date » par fiche
  const projection = useQuery({ queryKey: ['projection', id], queryFn: () => api.projection(id), enabled: p?.status === 'active' && p.children.length === 0 })
  const hasTasks = !referent || (mine.data ?? []).some((w) => w.kind === 'task' && w.project_id === id)
  // Téléphone et tablette (lot DC, P2.1) : synthèse en trois blocs, le reste replié
  const mobile = useMobile()
  // Gouvernance en vues (0.3.2, PR 4, décision du propriétaire) : Risques, Instances, Équipe, en adresse
  const [govAsked, setGov] = useSubView<GovernanceView>(GOVERNANCE_VIEW_IDS, 'risques', governanceBase(id))

  // Chargement, introuvable (projet invisible ou supprimé), refus, panne : l'enveloppe commune (0.7.2)
  if (!p)
    return (
      <QueryState query={query} shape="metrics" fallback={tr('La fiche du projet ne s’est pas chargée.')}>
        {() => null}
      </QueryState>
    )

  const a = p.access
  const govViews = governanceViews(p, hidden)
  const wanted = askedGovernanceView() ?? govAsked
  const gov: GovernanceView = govViews.some(([v]) => v === wanted) ? wanted : govViews[0][0]
  const edit = a.can_edit
  /** Projet lancé (rc.27, option C) : un changement du début, de la fin ou du budget prévu dit pourquoi */
  const save = async (body: ProjectPatch, label: string) => {
    const moved = movedFromReference(p.reference, p, body)
    if (moved.length) {
      const reason = await askReason(
        tr('Écart à la référence'),
        tr('Le projet est lancé : sa référence reste celle du lancement. Le motif figure au journal, avec l’écart.'),
        tr('Enregistrer'),
      )
      if (reason === null) return
      body = { ...body, reason }
    }
    saveRaw(body, label)
  }
  /** Action de cohérence (B-39) : nom du projet à taper, confirmation, ou « Annuler » seul (`lib/coherence.ts`) */
  const guarded = async (body: ProjectPatch, label: string) => {
    const ask = changeAsk(p, body, !hidden.has('peak'))
    if (ask && changeWeight(p, body) === 'nom' && !(await askTyped(ask.title, ask.text, p.name, ask.action))) return
    if (ask && changeWeight(p, body) === 'confirmer' && !(await askConfirm(ask.title, ask.text, ask.action))) return
    save(body, label)
  }
  /** Lancer le projet (rc.27, option B) : un geste explicite, qui fige la référence */
  const launch = async () => {
    // Porte de conformité (0.5.3) : la boîte liste les points manquants, ou refuse en mode bloquer
    if (await askLaunch(p.id, p.name, canReadCompliance(p, hidden.has('compliance'), me?.is_member === true))) actions.run(() => api.project.launch(p.id, p.version), tr('Projet lancé : référence figée'))
  }
  /** Poser la référence à tout moment (audit 0.1.18, P1) ; la reposer demande un motif */
  const setReference = async () => {
    if (!p.reference) {
      actions.run(() => api.project.reference(p.id, null, p.version), tr('Référence posée : les écarts se mesurent désormais'))
      return
    }
    const reason = await askReason(
      tr('Reposer la référence ?'),
      tr('Les dates, le budget et les jalons d’aujourd’hui deviennent la nouvelle référence ; les écarts repartent de zéro. Le motif figure au journal.'),
      tr('Reposer la référence'),
    )
    if (reason) actions.run(() => api.project.reference(p.id, reason, p.version), tr('Référence reposée'))
  }
  const isProgram = p.children.length > 0
  // La conformité se lit entre membres : un invité n'en demande rien (le serveur répond « introuvable », 0.7.4)
  const showCompliance = canReadCompliance(p, hidden.has('compliance'), me?.is_member === true)
  // Programme : les mêmes totaux que la liste des projets, hors sous-projets en préparation (0.1.18)
  const planned = isProgram ? (totalBudget(p) ?? 0) : (p.budget_planned ?? 0)
  const inPreparation = preparing(p)
  // Écarts à la référence d'un projet lancé (rc.27, option C)
  const ref = p.reference
  const canSetReference = edit && !isProgram && (p.status === 'active' || p.status === 'suspended')
  const endGap = dayGap(ref?.end_date, p.end_date)
  const refBudget = a.can_see_amounts && !isProgram && ref?.budget_planned != null && ref.budget_planned !== (p.budget_planned ?? 0) ? ref.budget_planned : null
  const committed = isProgram ? totalCommitted(p) : (p.budget_committed ?? 0)
  const progress = isProgram ? weightedProgress(p) : p.progress
  const draftNotice =
    p.status === 'draft' ? (
      <div role="status" className="flex flex-wrap items-center justify-between gap-3 rounded-ui border bg-swell/12 px-4 py-3">
        <span>
          <strong className="font-semibold">{tr('En préparation.')}</strong>{' '}
          {tr('Le projet se monte librement ; il n’entre ni dans les totaux du portefeuille ni dans les indicateurs, et seuls son équipe, son commanditaire, les pilotes et l’administration le voient.')}
        </span>
        {edit && <Button size="sm" variant="primary" onClick={() => void launch()}>{tr('Lancer le projet')}</Button>}
      </div>
    ) : null
  const today = localToday()
  const expected = isProgram
    ? p.status === 'active'
      ? expectedOfProgramme(p, today)
      : null
    : plannedToDate(p.status === 'active' ? expectedProgress(p.start_date, p.end_date, today) : null, projection.data)
  const nextMilestones = p.milestones.filter((m) => !m.done && !m.overdue)
  const overdueMilestones = p.milestones.filter((m) => !m.done && m.overdue).length
  const primary = p.themes.find((t) => t.is_primary)
  const types = (meta.data?.types ?? []).map((t) => [t.id, t.name] as const)
  // Onglet demandé par l'adresse, s'il existe pour cette personne ; sinon la synthèse
  const asked = tabFromHash(hashParam('onglet'))
  const tab = projectTabs(p, hidden).some((t) => t.id === asked) ? asked : 'synthese'
  // Onglet demandé mais fermé à la personne (revue des parcours 0.9.2) : on le dit, au lieu d'un
  // renvoi muet à la synthèse
  const refused = asked !== 'synthese' && tab === 'synthese'
  // Action principale du responsable : la météo et son commentaire, en tête de la synthèse
  const giveNews = () => {
    if (tab !== 'synthese') window.location.hash = projectPath(p.id)
    requestNews()
  }

  // Fiche du projet (rc.27, option A ; P4, 0.6.5) : l'essentiel d'abord, le reste sous « Détailler »
  const sheet = <ProjectSheet p={p} edit={edit} isProgram={isProgram} hidden={hidden} admin={Boolean(me?.is_admin)} member={Boolean(me?.is_member)} types={types} save={save} guarded={guarded} launch={launch} setRank={actions.setRank} canRank={a.can_rank} />

  /** Clôture qui fige (CL, 0.1.20) : rouvrir dit pourquoi, le motif va au journal */
  const reopen = async () => {
    const reason = await askReason(
      tr('Rouvrir « {name} » ?', { name: p.name }),
      tr('Le projet redevient en cours et se modifie à nouveau. Le motif figure au journal.'),
      tr('Rouvrir'),
    )
    if (reason) actions.run(() => api.project.reopen(p.id, reason), tr('Projet rouvert'))
  }
  const closedNotice = a.closed ? (
    <div role="status" className="flex flex-wrap items-center justify-between gap-3 rounded-ui border border-line bg-sunken/60 px-4 py-3">
      <span>
        <strong className="font-semibold">{p.status === 'stopped' ? tr('Projet arrêté : lecture seule.') : tr('Projet terminé : lecture seule.')}</strong>{' '}
        {p.archived_at
          ? tr('Il est rangé aux archives : les listes ne le montrent qu’avec le filtre « Archivés ».')
          : a.can_close_out
            ? tr('Son bilan et ses bénéfices se complètent encore ; le reste ne bouge plus.')
            : tr('Le reste ne bouge plus.')}
      </span>
      <span className="flex flex-wrap gap-2">
        {a.can_close_out &&
          (p.archived_at ? (
            <Button size="sm" onClick={() => actions.run(() => api.project.unarchive(p.id), tr('Projet désarchivé'))}>{tr('Désarchiver')}</Button>
          ) : (
            <Button size="sm" onClick={() => actions.run(() => api.project.archive(p.id), tr('Projet archivé'))}>{tr('Archiver')}</Button>
          ))}
        {a.can_reopen && <Button size="sm" variant="primary" onClick={() => void reopen()}>{tr('Rouvrir le projet')}</Button>}
      </span>
    </div>
  ) : null
  // Repères du projet, à côté de « Fiche complète » : qui, pour qui, où (revue du design, 0.1.18)
  // Le responsable est en tête de la synthèse (A3, 0.8.5) : les repères ne le redisent pas
  const sheetSummary = [
    p.sponsor_name ? tr('{name}, commanditaire', { name: p.sponsor_name }) : null,
    p.portfolio ? [p.portfolio.org_unit?.name, p.portfolio.name].filter(Boolean).join(' · ') : null,
    p.rank !== null ? tr('rang {rank}', { rank: p.rank }) : null,
  ]
    .filter(Boolean)
    .join(' · ')
  // Description et objectif en tête de la synthèse (A3, 0.8.5), repliés à deux lignes ; un lecteur
  // ne voit rien quand elle manque
  const description =
    edit || p.objective ? (
      <EditableText
        label={tr('Description et objectif')}
        multiline
        maxLength={2000}
        value={p.objective ?? ''}
        images={{ kind: 'project', id: p.id }}
        placeholder={edit ? tr('Ajouter la description et l\'objectif du projet en une ou deux phrases') : tr('Description et objectif non renseignés')}
        className="text-[length:var(--sl-text)] leading-relaxed"
        disabled={!edit}
        onSave={(objective) => save({ objective: objective || null }, tr('Description et objectif modifiés'))}
      />
    ) : null
  const essentials = <ProjectEssentials project={p} description={description} mobile={mobile} />

  return (
    <div className="flex flex-col gap-6 max-lg:gap-3">
      <ProjectSubHead
        id={p.id}
        name={p.name}
        project={isProgram ? { ...p, weather: consolidatedWeather(p) } : p}
        active={tab}
        parents={p.breadcrumb}
        actions={
          <>
          {/* Discuter (lot DK) : jamais pour un prestataire (sa tâche seulement) ; le serveur
              refuse de toute façon un projet que la personne ne lit pas */}
          {!a.vendor_view && <><DiscussButton kind="project" id={p.id} /><PointButton project={p} /></>}
          {/* Menu « … » : Agile à l'échelle d'un programme (0.6.6), rattachement à un programme (0.6.9) */}
          {edit && <ProjectMenu project={p} scale={p.kind === 'program' && !hidden.has('agile_scale')} attach={!a.closed} />}
          {/* Un seul bouton plein (0.8.3, règle des actions par défaut) : décider, puis la météo d'un
              projet sans nouvelles, puis les tâches du contributeur, sinon la saisie rapide */}
          <ProjectDefaultAction
            projectId={p.id}
            ownPrimary={(p.status === 'draft' && edit) || a.can_reopen}
            weather={p.status !== 'draft' && edit ? { onSelect: giveNews, quiet: withoutNews(p, localToday()) } : undefined}
            myTasks={p.status !== 'draft' && !edit && a.can_update_progress && !isProgram && planning && hasTasks ? () => setMyTasks(true) : undefined}
          />
          </>
        }
      />

      {a.can_update_progress && !isProgram && planning && hasTasks && (
        <MyTasksPanel projectId={p.id} projectName={p.name} planningHref={planPath(p.id)} open={myTasks} onOpenChange={setMyTasks} />
      )}
      {a.vendor_view && (
        <div className="rounded-ui border border-line bg-sunken/60 px-4 py-3 text-muted">{tr('Vue prestataire : vous voyez les jalons du projet et les tâches confiées à votre entreprise, dont vous mettez à jour l\'avancement dans le planning.')}</div>
      )}
      {refused && <AccessDenied inline message={tr('Cette partie du projet ne vous est pas ouverte : voici sa synthèse.')} />}
      {closedNotice}
      {!edit && !a.vendor_view && !a.closed && (
        <>
          <p className="m-0 text-[length:var(--sl-text-small)] text-muted max-lg:hidden">
            {a.business_referent
              ? a.can_see_amounts
                ? tr('Référent métier. Vous suivez ce projet pour le métier : vous lisez son budget et écrivez dans ses échanges.')
                : tr('Référent métier. Vous suivez ce projet pour le métier : vous écrivez dans ses échanges.')
              : a.role === 'contributor' ? tr('Lecture seule : votre rôle sur ce projet est {v}.', { v: tr('Contributeur (avancement des tâches dans le planning)') }) : tr('Lecture seule : vous consultez ce projet.')}
          </p>
          {/* Au téléphone (rc.8) : une ligne, et l'action du contributeur, que l'en-tête ne porte plus */}
          <p className="m-0 flex flex-wrap items-center gap-x-2 text-[length:var(--sl-text-min)] text-muted lg:hidden">
            <span>{a.business_referent ? tr('Référent métier') : a.role === 'contributor' ? tr('Lecture seule · {v}', { v: tr('Contributeur') }) : tr('Lecture seule')}</span>
            {a.can_update_progress && !isProgram && planning && hasTasks && (
              <button type="button" onClick={() => setMyTasks(true)} className="inline-flex min-h-[var(--sl-target-min)] items-center bg-transparent p-0 font-semibold text-accent">{tr('Mettre à jour mes tâches')}</button>
            )}
          </p>
        </>
      )}

      {tab === 'synthese' && mobile && (
        <MobileSynthesis
          project={p}
          progress={progress}
          weather={isProgram ? consolidatedWeather(p) : p.weather}
          planned={isProgram ? planned : p.budget_planned}
          committed={isProgram ? committed : p.budget_committed}
          canGiveNews={edit && !isProgram && p.status !== 'draft'}
          canSetProgrammeWeather={edit && isProgram}
          onWeather={actions.setWeather}
          toHandle={!a.vendor_view && <ToHandle project={p} />}
          timeline={<ProjectOverview vertical project={p} progress={progress} weather={null} expected={expected} planned={null} committed={null} projection={isProgram ? null : projection.data} showMeetings={false} showBenefits={false} />}
          notice={draftNotice}
          essentials={essentials}
        />
      )}
      {tab === 'synthese' && !mobile && essentials}
      {tab === 'synthese' && !mobile && (
        <ProjectOverview
          project={p}
          progress={progress}
          weather={p.status === 'draft' ? null : isProgram ? consolidatedWeather(p) : p.weather}
          expected={expected}
          planned={isProgram ? planned : p.budget_planned}
          committed={isProgram ? committed : p.budget_committed}
          projection={isProgram ? null : projection.data}
          showMeetings={!a.vendor_view && !hidden.has('instances')}
          showBenefits={!a.vendor_view && !hidden.has('governance')}
        />
      )}
      {/* D14 (0.1.20) : le sprint en cours, pour rendre compte en deux minutes */}
      {tab === 'synthese' && p.method === 'scrum' && p.status === 'active' && !a.vendor_view && !hidden.has('sprints') && <CurrentSprint projectId={p.id} />}
      {tab === 'synthese' && isProgram && <ProgrammeOutlook project={p} benefits={!a.vendor_view && !hidden.has('governance')} />}
      {/* Sous-projets d'un programme hors du pli, près des bénéfices (retour du 07/12, 0.9.3) */}
      {tab === 'synthese' && isProgram && (
        <Panel title={tr('Sous-projets ({length})', { length: p.children.length })} action={edit && !a.closed ? <AddToProgramme programme={p} /> : undefined}>
          {/* Programme créé vide (0.8.2) : le dire, et le « + » pour le remplir */}
          {p.children.length === 0 && <EmptyState size="block" className="px-5">{edit ? tr('Aucun projet dans ce programme pour l’instant : ajoutez-en un par le bouton +.') : tr('Aucun projet dans ce programme pour l’instant.')}</EmptyState>}
          {me?.user.id === p.sponsor_id && <p className="m-0 px-5 py-2 text-muted">{tr('Commanditaire du programme : vous voyez aussi ses sous-projets restreints et confidentiels.')}</p>}
          {p.children.map((c) =>
            c.masked ? (
              <div key={c.id} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-0.5 sm:grid-cols-[minmax(0,1fr)_auto_120px] border-t border-line px-5 py-2.5 text-muted first:border-t-0">
                <span className="flex items-center gap-1.5 truncate max-sm:col-span-2" title={tr('Projet confidentiel, réservé à son équipe')}>
                  <LockIcon size={12} />{' '}{tr('Projet confidentiel')}<span className="sr-only">{' '}{tr('(réservé à son équipe)')}</span></span>
                <span />
                <span className="text-right font-data">{euros(c.budget_planned)}</span>
              </div>
            ) : (
            <a key={c.id} href={projectPath(c.id)} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-0.5 sm:grid-cols-[minmax(0,1fr)_auto_120px] border-t border-line px-5 py-2.5 text-ink no-underline first:border-t-0 hover:bg-sunken/60">
              <span className="min-w-0 font-medium max-sm:col-span-2" title={c.name}><CodedName code={c.code} name={c.name} fixed /></span>
              {c.status === 'draft' ? <span className="text-swell">{tr('En préparation')}</span> : c.weather ? <WeatherBadge weather={c.weather} /> : <span />}
              <span className="text-right font-data text-muted">
                {c.progress} % · {euros(c.budget_planned)}
              </span>
            </a>
            ))}
        </Panel>
      )}
      {tab === 'increments' && <IncrementsTab project={p} />}
      {tab === 'synthese' && (
        <SheetFold mobile={mobile} startOpen={p.status === 'draft' || isProgram} summary={sheetSummary}>
        {/* Au téléphone, « Demande d’origine » le dit déjà en tête : pas de second fil dans les détails */}
        {!mobile && <ContextTrail kind="project" id={p.id} decided />}
      <section aria-label={tr('Fiche du projet')} className="flex flex-col gap-3">
        {/* Revue du design (0.1.18, règle 5) : la fiche en paires libellé et valeur, plus de chaîne à points */}
        <dl className="m-0 grid grid-cols-2 gap-x-8 gap-y-3 border-y border-line py-3 lg:grid-cols-4">
          {/* Responsable, statut et méthode sont en tête de la synthèse (A3, 0.8.5) : pas redits ici */}
          {/* Le commanditaire se lit dès la fiche, pas seulement dans les paramètres (audit DGS, C15) */}
          {p.sponsor_name && <Fact label={tr('Commanditaire')}>{p.sponsor_name}</Fact>}
          {p.portfolio?.org_unit?.name && <Fact label={tr('Direction')}>{p.portfolio.org_unit.name}</Fact>}
          {p.portfolio && (
            <Fact label={tr('Portefeuille')}>
              {me?.is_member && !hidden.has('planning_multi') ? <a href={`#/planning?portefeuille=${p.portfolio.id}`} className="sl-link" title={tr('Planning du portefeuille')} aria-label={tr('Planning du portefeuille {name}', { name: p.portfolio.name })}>{p.portfolio.name}</a> : p.portfolio.name}
            </Fact>
          )}
          {primary && <Fact label={tr('Thème')}>{primary.name}</Fact>}
          {(p.plan_tier || p.rank !== null) && (
            <Fact label={tr('Place dans le plan')}>
              {[p.plan_tier ? (p.plan_tier === 'flagship' ? tr('Projet phare') : tr('Structurant')) : null, p.rank !== null ? tr('rang {rank}', { rank: p.rank }) : null].filter(Boolean).join(' · ')}
            </Fact>
          )}
          {p.kind !== 'project' && <Fact label={tr('Nature')}>{kindLabel[p.kind]}</Fact>}
          {p.visibility !== 'open' && (
            <Fact label={tr('Visibilité')}>
              <span title={visibilityMeaning[p.visibility]}>{visibilityLabel[p.visibility]}</span>
            </Fact>
          )}
        </dl>
        <p className="m-0 flex flex-wrap items-center gap-x-5 gap-y-1">
          {/* Paramètres du projet (rc.27, option A) : la fiche, l'équipe et la corbeille, à part */}
          {hasSettings(p) && (
            <a href={settingsPath(p.id)} className="sl-link">{tr('Paramètres du projet')}</a>
          )}
          {/* 0.1.17 (E19) : la fiche d'une page, à diffuser */}
          <ProjectSheetButton project={p} progress={progress} weather={isProgram ? consolidatedWeather(p) : p.weather} planned={isProgram ? planned : p.budget_planned} committed={isProgram ? committed : p.budget_committed} spent={isProgram ? null : p.budget_spent} />
          {/* Le dossier complet, fait par le serveur selon les droits (0.2.2, puis 0.3.0) */}
          <ProjectDossierButton project={p} />
        </p>
      </section>

        {/* En préparation (rc.27, option B) : monté librement, hors des totaux, jusqu'au lancement */}
        {/* Au téléphone, il est en tête de la synthèse, pas replié sous « Détails » (audits 0.1.11) */}
        {!mobile && draftNotice}
        {p.protected_milestone_at_risk && (
          <div role="alert" className="flex flex-wrap items-center gap-2 rounded-ui border border-rough/40 bg-rough/10 px-4 py-3 text-rough">
            <WeatherIcon weather="rough" size={18} />
            {/* Un lecteur lit le constat, pas une consigne de chef de projet (audit élu, C18) */}
            {!edit ? (
              tr('Le planning dépasse une date protégée (contractuelle ou réglementaire).')
            ) : p.has_plan && planning ? (
              <>{tr('Le planning dépasse une date protégée (contractuelle ou réglementaire).')}{' '}{hidden.has('planning') ? tr('Rattrapez dans le planning') : <a href={planPath(p.id)} className="underline">{tr('Rattrapez dans le planning')}</a>}{' '}{tr('ou renégociez le jalon ci-dessous.')}</>
            ) : (
              tr('La fin prévue dépasse une date protégée (contractuelle ou réglementaire). Avancez la fin prévue ou renégociez le jalon.')
            )}
          </div>
        )}

        {/* Le haut de la synthèse dit déjà ces chiffres (retour du 05/12, puis A3 à toute largeur) :
            ce relevé ne s'ouvre que pour les modifier, ou pour les lire en détail */}
        {/* Une seule « synthèse » (0.9.3) : le bouton dit ce qu'il ouvre ; au téléphone, un programme
            n'en a pas, sa météo consolidée et ses chiffres sont déjà en haut */}
        {!figures ? (
          mobile && isProgram ? null : (
          <Button
            ref={figuresToggle}
            size="sm"
            variant="secondary"
            className="self-start"
            onClick={() => {
              figuresFocus.current = 'region'
              setFigures(true)
            }}
          >
            {edit && !isProgram ? tr('Modifier l’avancement, le budget et les dates') : tr('Voir l’avancement, le budget et les dates')}
          </Button>
          )
        ) : (
        <div className="flex flex-col gap-2">
        <section role="region" tabIndex={0} aria-label={tr('Synthèse')} className="sl-metrics" ref={figuresRef}>
          <div className="sl-metric">
            {isProgram ? (
              // Programme : la météo affichée partout est la consolidée ; la déclaration du
              // responsable reste visible et modifiable, sans être confondue (UX-004)
              <>
                <span className="sl-metric-value"><WeatherBadge weather={consolidatedWeather(p)} /></span>
                <span className="sl-metric-label">{tr('Météo, consolidée')}</span>
                {consolidatedWeather(p) !== p.weather && (
                  <span className="text-[length:var(--sl-text-small)] text-muted">
                    {(() => {
                      const hard = leaves(p).filter((c) => c.weather === 'rough')
                      return hard.length ? tr('{length} sous-projet{v} en grosse mer : {join}', { length: hard.length, v: hard.length > 1 ? 's' : '', join: hard.map((c) => c.name).join(', ') }) : tr('Selon la part du budget en difficulté')
                    })()}
                  </span>
                )}
                <span className="mt-1 flex flex-wrap items-center gap-2 text-[length:var(--sl-text-small)] text-muted">{tr('Déclarée par le responsable :')}<WeatherField value={p.weather} edit={edit} onPick={actions.setWeather} />
                </span>
              </>
            ) : p.status === 'draft' ? (
              // En préparation (audit visuel 0.1.11) : pas de météo avant le lancement
              <>
                <span className="sl-metric-value text-muted">—</span>
                <span className="sl-metric-label">{tr('Météo, déclarée au lancement')}</span>
              </>
            ) : (
              <>
                <span className="sl-metric-value"><WeatherField value={p.weather} edit={edit} onPick={actions.setWeather} /></span>
                <span className="sl-metric-label">{tr('Météo')}</span>
              </>
            )}
          </div>
          <Stat
            label={tr('Avancement')}
            note={
              <>
                {/* Repère « prévu à date » (#307, point 8) : celui de la projection, sinon le rythme du calendrier */}
                <div className="sl-progress relative h-1.5 rounded-full bg-sunken">
                  <div className="h-1.5 rounded-full bg-accent" style={{ width: `${progress}%` }} />
                  {expected !== null && (
                    <span aria-hidden="true" className="absolute -top-1 h-3.5 w-1 -translate-x-1/2 rounded-full bg-swell ring-2 ring-bg" style={{ left: `${expected}%` }} />
                  )}
                </div>
                {expected !== null && (
                  <span className={cn('mt-1 block', progress + 10 < expected ? 'text-swell' : undefined)}>{tr('prévu à date : {expected} %', { expected })}</span>
                )}
              </>
            }
          >
            {isProgram || p.has_plan || !edit ? (
              <span title={isProgram ? tr('Calculé à partir des sous-projets') : tr('Calculé depuis le planning')}>{pct(progress)}</span>
            ) : (
              <EditableNumber label={tr('Avancement')} value={p.progress} min={0} max={100} suffix="%" onSave={(v) => save({ progress: v }, tr('Avancement : {v} %', { v }))} />
            )}
          </Stat>
          <Stat
            label={tr('Budget engagé / prévu')}
            note={
              !a.can_see_amounts
                ? tr('Montants réservés aux responsables, aux pilotes et à la direction')
                : planned
                  ? tr('{round} % de l\'enveloppe engagée{v}', { round: Math.round((committed / planned) * 100), v: p.budget_spent ? tr(' · {euros} facturés', { euros: euros(p.budget_spent) }) : '' }) +
                    (isProgram && inPreparation.count ? tr(' · hors {euros} en préparation', { euros: euros(inPreparation.budget) }) : '')
                  : tr('Aucun budget prévu')
            }
          >
            {!a.can_see_amounts ? (
              <span className="text-muted">—</span>
            ) : isProgram || !edit || budget.data?.manual === false ? (
              <span title={budget.data?.manual === false ? tr('Calculé depuis les lignes de budget et les commandes') : undefined}>
                {euros(committed)} <span className="text-[length:var(--sl-text-min)] text-muted">/ {euros(planned)}</span>
              </span>
            ) : (
              <span className="flex flex-wrap items-baseline gap-1">
                <EditableNumber label={tr('Budget engagé en k€')} value={Math.round((p.budget_committed ?? 0) / 1000)} display={euros(p.budget_committed)} suffix="k€" onSave={(v) => save({ budget_committed: v * 1000 }, tr('Budget engagé modifié'))} />
                <span className="text-[length:var(--sl-text-min)] text-muted">/</span>
                <EditableNumber label={tr('Budget prévu en k€')} value={Math.round((p.budget_planned ?? 0) / 1000)} display={<span className="text-[length:var(--sl-text-min)] text-muted">{euros(p.budget_planned)}</span>} suffix="k€" onSave={(v) => save({ budget_planned: v * 1000 }, tr('Budget prévu modifié'))} />
              </span>
            )}
            {refBudget !== null && (
              <span className="block text-[length:var(--sl-text-min)] text-muted">{tr('Référence : {v}', { v: euros(refBudget) })}</span>
            )}
          </Stat>
          <Stat
            label={tr('Fin prévue')}
            note={
              p.has_plan || !edit ? (
                <span>{tr('Début {day}', { day: day(p.start_date) })}{p.has_plan && (
                    <>
                      {' · '}
                      {planning ? (
                        hidden.has('planning') ? tr('calculé depuis le planning') : <a href={planPath(p.id)} className="sl-link">{tr('calculé depuis le planning')}</a>
                      ) : (
                        tr('calculé depuis le planning')
                      )}
                    </>
                  )}
                </span>
              ) : (
                <span className="flex items-center gap-1">{tr('Début')}<EditableDate label={tr('Date de début')} value={p.start_date} display={day(p.start_date)} onSave={(v) => v && save({ start_date: v }, tr('Date de début modifiée'))} />
                </span>
              )
            }
          >
            {p.has_plan || !edit ? (
              <span>{day(p.end_date)}</span>
            ) : (
              <EditableDate label={tr('Fin prévue')} value={p.end_date} display={day(p.end_date)} onSave={(v) => v && save({ end_date: v }, tr('Fin prévue : {day}', { day: day(v) }))} />
            )}
            {endGap !== null && (
              <span className={cn('block text-[length:var(--sl-text-min)]', endGap > 0 ? 'text-rough' : 'text-muted')}>
                {tr('Référence : {day} ({gap})', { day: day(ref?.end_date), gap: signedDays(endGap) })}
              </span>
            )}
            {canSetReference && (
              <button type="button" className="block text-[length:var(--sl-text-min)] text-accent hover:underline" onClick={() => void setReference()}>
                {ref ? tr('Reposer la référence…') : tr('Poser la référence')}
              </button>
            )}
          </Stat>
        </section>
          <Button
            variant="link"
            size="word"
            className="-ml-2 self-start"
            aria-label={tr('Réduire le relevé')}
            onClick={() => {
              figuresFocus.current = 'button'
              setFigures(false)
            }}
          >
            {tr('Réduire')}
          </Button>
        </div>
        )}

          {/* Regroupé par question (rc.14) : mêmes questions, même ordre que la Gouvernance */}
          <div className="flex flex-col gap-8">
            <QuestionGroup screen="projet.synthese" question="status" className="sl-blocs lg:grid-cols-2 lg:grid-flow-row-dense lg:[&>*:last-child:nth-child(odd)]:col-span-2">
            {/* Programme sans jalon propre (audit visuel 0.1.11) : pas de bloc vide, ses sous-projets portent les leurs */}
            {!(isProgram && p.milestones.length === 0) && <Panel title={tr('Jalons')} action={<span className="text-muted">{tr('{v}{length} à venir', { v: overdueMilestones ? tr('{overdueMilestones} en retard · ', { overdueMilestones }) : '', length: nextMilestones.length })}</span>}>
              {p.milestones.length === 0 && <p className="m-0 px-5 py-4 text-muted">{edit ? tr('Aucun jalon : ajoutez le premier ci-dessous.') : tr('Aucun jalon.')}</p>}
              {p.milestones.map((m) => (
                <MilestoneRow key={m.id} m={m} actions={actions} access={a} />
              ))}
              {edit && <AddMilestone actions={actions} />}
            </Panel>}
              {!isProgram && p.status === 'active' && <ProjectionPanel projectId={p.id} />}
              {/* Projet client (lot PB, rc.20) : dans le privé, ou dès qu'un client est saisi */}
              {/* 0.1.17 (E29) : pas de bloc vide devant un invité qui ne voit pas les montants */}
              {!a.vendor_view && !isProgram && (me?.sector === 'private' || p.client_name) && (a.can_see_amounts || me?.is_member !== false) && <ClientPanel project={p} edit={edit} save={save} />}
              {/* Bénéfices attendus et bilan de clôture (rc.12, lot EC) */}
              {!a.vendor_view && !hidden.has('governance') && <BenefitsPanel projectId={p.id} status={p.status} />}
              {/* Équipes sollicitées (0.1.8) : toutes directions, coût interne si montants visibles */}
              {!a.vendor_view && me?.is_member && !hidden.has('teams') && p.status === 'active' && <ProjectTeamsPanel projectId={p.id} />}
              {!a.vendor_view && <DependenciesPanel projectId={p.id} />}
            </QuestionGroup>
            <QuestionGroup screen="projet.synthese" question="history">
            <Panel title={a.vendor_view ? tr('Vos dernières actions') : tr('Activité récente')}>
              {activity.data?.length === 0 && <p className="m-0 px-5 py-4 text-muted">{tr('Aucune modification pour l\'instant.')}</p>}
              {activity.data?.slice(0, 5).map((entry) => (
                <div key={entry.id} className="flex flex-col gap-0.5 border-t border-line px-5 py-2.5 first:border-t-0">
                  <span>{entry.summary}</span>
                  <span className="text-[length:var(--sl-text-small)] text-muted">
                    {dateTime(entry.created_at)}
                    {entry.author ? ` · ${entry.author}` : ''}
                    {entry.account_type && entry.account_type !== 'member' ? ` (${accountLabel[entry.account_type].toLowerCase()})` : ''}
                  </span>
                </div>
              ))}
            </Panel>
            </QuestionGroup>
          </div>
        </SheetFold>
      )}
      {/* Conformité après « Fiche complète » (A3, 0.8.5), pour un projet comme pour un programme (0.7.4) */}
      {tab === 'synthese' && showCompliance && <Suspense fallback={null}><ComplianceBlock projectId={p.id} status={p.status} /></Suspense>}

      {tab === 'budget' && (withBudget ? <BudgetPanel projectId={p.id} projectName={p.name} /> : isProgram && a.can_see_amounts && !a.vendor_view && <ProgrammeBudgetPanel projectId={p.id} projectName={p.name} />)}

      {tab === 'gouvernance' && !a.vendor_view && (
        // Une vue à la fois (0.3.2, PR 4) : Risques, Instances, Équipe ; boutons de vue à l'ordinateur,
        // feuille « Aller à » au téléphone ; chaque vue garde ses groupes par question (rc.14)
        <div className="flex flex-col gap-8">
          <Segmented label={tr('Vue de la gouvernance')} value={gov} options={govViews} onChange={setGov} className="w-fit max-lg:hidden" />
          {gov === 'risques' && (a.can_see_risks || !hidden.has('instances')) && (
            <QuestionGroup screen="projet.gouvernance" question="blocking">
              {/* Risques (rc.7, lot R1) : matrice et liste, dans les droits de la personne */}
              {a.can_see_risks && <RisksPanel project={p} actions={actions} edit={edit} />}
              {!hidden.has('instances') && a.can_see_risks && <ArbitrationsPanel project={p} />}
            </QuestionGroup>
          )}
          {gov === 'instances' && (
          <QuestionGroup screen="projet.gouvernance" question="status" className={hidden.has('instances') ? undefined : 'sl-blocs lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]'}>
            {!hidden.has('instances') && <InstancesPanel project={p} />}
            <Panel title={tr('Météo dans le temps')}>
              {p.weather_history.length === 0 && <p className="m-0 px-5 py-4 text-muted">{tr('Pas encore d\'historique.')}</p>}
              {p.weather_history.map((w) => (
                <div key={w.id} className="flex flex-col gap-1 border-t border-line px-5 py-2.5 first:border-t-0">
                  <div className="flex items-center justify-between gap-2">
                    <WeatherBadge weather={w.weather} />
                    <span className="text-[length:var(--sl-text-small)] text-muted">{dateTime(w.created_at)}</span>
                  </div>
                  {w.comment && <p className="m-0 text-muted">{w.comment}</p>}
                </div>
              ))}
            </Panel>
          </QuestionGroup>
          )}
          {gov === 'equipe' && (
            <>
          <QuestionGroup screen="projet.gouvernance" question="people" className={!isProgram && !hidden.has('time') ? 'sl-blocs lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]' : undefined}>
            {/* L'équipe se gère dans Paramètres (rc.27) ; qui ne la gère pas la consulte ici */}
            {!hasSettings(p) && <CrewPanel project={p} />}
            {/* Temps nominatifs : contributeurs et au-dessus, jamais un prestataire (l'API refuse sinon) */}
            {!isProgram && !hidden.has('time') && a.can_update_progress && !a.vendor_view && <ProjectTimePanel projectId={p.id} />}
          </QuestionGroup>
          <QuestionGroup screen="projet.gouvernance" question="history">
            <Panel title={a.vendor_view ? tr('Vos dernières actions') : tr('Activité récente')}>
              {activity.data?.length === 0 && <p className="m-0 px-5 py-4 text-muted">{tr('Aucune modification pour l\'instant.')}</p>}
              {activity.data?.slice(0, 12).map((entry) => (
                <div key={entry.id} className="flex flex-col gap-0.5 border-t border-line px-5 py-2.5 first:border-t-0">
                  <span>{entry.summary}</span>
                  <span className="text-[length:var(--sl-text-small)] text-muted">
                    {dateTime(entry.created_at)}
                    {entry.author ? ` · ${entry.author}` : ''}
                    {entry.account_type && entry.account_type !== 'member' ? ` (${accountLabel[entry.account_type].toLowerCase()})` : ''}
                  </span>
                </div>
              ))}
            </Panel>
          </QuestionGroup>
            </>
          )}
        </div>
      )}

      {/* Paramètres du projet (rc.27, option A) : ce qui touche sa structure, à part du travail courant */}
      {tab === 'parametres' && hasSettings(p) && (
        <div className="flex flex-col gap-6">
          <p className="m-0 max-w-3xl text-muted">{tr('Ce qui définit le projet : sa fiche, son équipe et ses droits, sa corbeille. Le suivi courant (météo, avancement, jalons, budget consommé) reste dans la synthèse.')}</p>
          {edit && <Panel title={tr('Fiche du projet')}>{sheet}</Panel>}
          {/* Dépôt de code (§ 12.37) : un réglage du projet, sorti des rapports agiles */}
          {/* Sans gestion de projets (« Pilotage seul »), pas de lien avec les outils de développement (#560) */}
          {devLinks && <ProjectCodeCard projectId={p.id} />}
          <CrewPanel project={p} />
          {edit && <TrashPanel projectId={p.id} />}
        </div>
      )}

      {tab === 'echanges' && a.vendor_view && (
        <Panel title={tr('Fichiers partagés avec vous')}>
          <StoragePanel projectId={p.id} />
        </Panel>
      )}
      {tab === 'echanges' && !a.vendor_view && (
        <div className="flex flex-col gap-6">
          <MarkExchangesRead projectId={p.id} ids={p.unread_exchange_ids} />
          <Panel title={tr('Documents et échanges')}>
            <StoragePanel projectId={p.id} />
            <ThreadPanel kind="project" id={p.id} projectId={p.id} show="comments" />
          </Panel>
          {edit && p.visibility !== 'confidential' && <ChannelsPanel projectId={p.id} restricted={p.visibility === 'restricted'} />}
        </div>
      )}
    </div>
  )
}
