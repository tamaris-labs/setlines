import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

import { api, type CreateOptions, type ProjectProposal, type Template, type Visibility } from '../../api'
import { aiStatusQuery } from '../../components/AssistantPanel'
import { Badge } from '../../components/ui/Badge'
import { Card } from '../../components/ui/Card'
import { Combobox } from '../../components/ui/Combobox'
import { Detail } from '../../components/ui/Detail'
import { Checkbox, Field, Input, Select, Textarea } from '../../components/ui/Field'
import { FormShell } from '../../components/ui/FormShell'
import type { Issue } from '../../lib/apiError'
import { Segmented } from '../../components/ui/Tabs'
import { toast } from '../../components/ui/toast'
import { visibilityLabel, visibilityMeaning } from '../../lib/access'
import { cn } from '../../lib/cn'
import { addDays, day, daysBetween, nextMonday } from '../../lib/format'
import { hashParam, planPath } from '../../lib/router'
import { agileApi } from '../../api/agile'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { tr, locale } from '../../lib/i18n'
import { methodName } from '../../lib/method'
import { createGate } from '../../lib/createGate'
import { useMe } from '../../lib/session'
import { useMobile } from '../../lib/breakpoint'
import { defaultTemplateId, templatesFor, useHidden } from '../../lib/modules'
/** Le nom prend le focus sans faire défiler la page au-delà du titre (0.3.0, lot 1) */
const focusQuietly = (el: HTMLInputElement | null) => el?.focus({ preventScroll: true })


function TemplateCard({ t, selected, onPick }: { t: Template; selected: boolean; onPick: () => void }) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      onClick={onPick}
      className={cn(
        'flex h-full min-w-0 flex-col gap-2 overflow-hidden rounded-ui border bg-surface p-4 text-left transition-colors',
        selected ? 'border-accent ring-2 ring-accent/30' : 'border-line hover:border-line-strong',
      )}
    >
      <span className="flex items-center justify-between gap-2">
        <span className="min-w-0 font-semibold [overflow-wrap:anywhere]">{t.name}</span>
        {t.name !== methodName(t.method) && (
          <Badge tone={selected ? 'accent' : 'neutral'} className="shrink-0 whitespace-nowrap">
            {methodName(t.method)}
          </Badge>
        )}
      </span>
      <span className="text-[length:var(--sl-text-small)] text-muted">{t.description}</span>
      <ol className="m-0 mt-auto flex w-full min-w-0 list-none flex-col gap-0.5 p-0 text-[length:var(--sl-text-small)]">
        {t.outline.map((o) => (
          <li key={o.phase} className="truncate">
            <span className="font-medium">{o.phase}</span>
            <span className="text-muted"> · {o.steps.length > 3 ? `${o.steps.slice(0, 3).join(', ')}…` : o.steps.join(', ')}</span>
          </li>
        ))}
      </ol>
      <span className="text-[length:var(--sl-text-min)] text-muted">
        {tr('Durée proposée : {weeks} semaines', { weeks: t.weeks })}
        {t.suggested_for && <span className="ml-2 font-semibold text-ink">{t.suggested_for === 'essential' ? tr('Proposé : entité essentielle') : tr('Proposé : entité importante')}</span>}
      </span>
    </button>
  )
}

function Form({ options, template, templates, onPick, proposal, source }: { options: CreateOptions; template: Template; templates: Template[]; onPick: (id: string) => void; proposal: ProjectProposal | null; source: File | null }) {
  // Au téléphone, le clavier ne s'ouvre pas de lui-même (0.3.1, lot 3)
  const mobile = useMobile()
  const [choosing, setChoosing] = useState(false)
  // Taille Équipe (0.2.1, E1) : ni vue d'ensemble ni portefeuille à choisir quand il n'y en a qu'un
  const hidden = useHidden(useMe().data)
  const small = hidden.has('map')
  const qc = useQueryClient()
  const canTop = options.portfolios.length > 0
  // « + » d'un programme (0.8.2) : « #/nouveau?parent=… » préremplit « Sous-projet de »
  const asked = hashParam('parent')
  const preParent = asked && options.parents.some((p) => p.id === asked) ? asked : null
  const [where, setWhere] = useState<'top' | 'sub'>(canTop && !preParent ? 'top' : 'sub')
  // Programme créé directement (0.8.2) : sans planning ni budget propres
  const [kind, setKind] = useState<'project' | 'program'>(hashParam('type') === 'programme' ? 'program' : 'project')
  const program = kind === 'program'
  const [scaled, setScaled] = useState(false)
  const start0 = nextMonday(options.today)
  const [form, setForm] = useState({
    name: '',
    portfolio_id: options.portfolios[0]?.id ?? '',
    parent_id: preParent ?? options.parents[0]?.id ?? '',
    start_date: start0,
    end_date: addDays(start0, template.weeks * 7 - 1),
    team_id: '',
    type_id: '',
    visibility: 'open' as Visibility,
    draft: false,
    objective: '',
  })
  // Document d'origine : gardé dans le projet par défaut (0.6.4, 4b)
  const [keep, setKeep] = useState(true)
  const [endTouched, setEndTouched] = useState(false)
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }))

  // Fiche proposée à partir d'un document : la personne relit et corrige avant de créer
  useEffect(() => {
    if (!proposal) return
    setForm((f) => ({
      ...f,
      name: proposal.name,
      start_date: proposal.start_date ?? f.start_date,
      end_date: proposal.end_date ?? f.end_date,
      type_id: proposal.type_id ?? f.type_id,
      objective: proposal.objective ?? f.objective,
    }))
    setKeep(true)
    if (proposal.end_date) setEndTouched(true)
  }, [proposal])

  // Le modèle propose sa durée tant que la fin n'a pas été choisie à la main
  useEffect(() => {
    if (!endTouched) setForm((f) => ({ ...f, end_date: addDays(f.start_date, template.weeks * 7 - 1) }))
  }, [template, endTouched])

  const create = useMutation({
    mutationFn: () =>
      api.create.project({
        name: form.name.trim(),
        template_id: template.id,
        start_date: form.start_date,
        end_date: form.end_date,
        portfolio_id: where === 'top' ? form.portfolio_id : null,
        parent_id: where === 'sub' ? form.parent_id : null,
        team_id: form.team_id || null,
        type_id: form.type_id || null,
        visibility: form.visibility,
        draft: form.draft,
        objective: form.objective.trim() || null,
        program,
        ...(proposal && !program ? { manager: proposal.manager, budget_planned: proposal.budget_planned, theme_ids: proposal.theme_ids } : {}),
      }),
    onSuccess: async (project) => {
      // Agile à l'échelle coché à la création : la cadence part du début du programme
      if (program && scaled) {
        await agileApi.scale
          .set(project.id, { enabled: true, cadence_start: form.start_date })
          .catch(() => toast.error(tr('Le programme est créé, mais Agile à l’échelle n’a pas pu être activé : réglez-le depuis son menu « … ».')))
      }
      // Jalons et risques repris du document, par les routes usuelles de la fiche
      for (const m of proposal?.milestones ?? []) await api.project.addMilestone(project.id, { name: m.name, due_date: m.due_date, kind: 'internal' }).catch(() => undefined)
      for (const r of proposal?.risks ?? []) await api.project.addRisk(project.id, { label: r.label, severity: r.severity, action: r.action ?? undefined }).catch(() => undefined)
      // Document gardé : pièce jointe du projet, par la route d'envoi usuelle (taille, antivirus, droits)
      if (source && keep) {
        await api.files.upload(project.id, source, null).catch((e: Error) => toast.error(tr('Le document n’a pas pu être joint au projet : {message}', { message: e.message })))
      }
      qc.invalidateQueries({ queryKey: ['projects'] })
      qc.invalidateQueries({ queryKey: ['summary'] })
      qc.invalidateQueries({ queryKey: ['create-options'] })
      if (program) {
        toast.success(tr('Le programme « {name} » est créé : ajoutez-lui ses projets par le bouton +', { name: project.name }))
        window.location.hash = `#/projets/${project.id}`
        return
      }
      toast.success(tr('« {name} » est créé, ajustez son planning', { name: project.name }))
      window.location.hash = template.detailed ? planPath(project.id) : `#/projets/${project.id}`
    },
  })
  // Bouton plein toujours actif (décision 9) : l'envoi montre ce qui manque, sous le champ
  const validate = (): Issue[] => [
    ...(form.name.trim().length < 2 ? [{ field: 'name', text: tr('Le nom est à renseigner (deux caractères au moins)') }] : []),
    ...(!form.start_date ? [{ field: 'start_date', text: tr('La date de début est à renseigner') }] : []),
    ...(form.start_date && form.end_date < form.start_date ? [{ field: 'end_date', text: tr('La fin prévue ne peut pas précéder le début') }] : []),
    ...(where === 'top' && !form.portfolio_id ? [{ field: 'portfolio_id', text: tr('Choisissez un portefeuille') }] : []),
    ...(where === 'sub' && !form.parent_id ? [{ field: 'parent_id', text: program ? tr('Choisissez le programme parent') : tr('Choisissez le projet parent') }] : []),
  ]
  const weeks = Math.max(1, Math.round((daysBetween(form.start_date, form.end_date) + 1) / 7))

  return (
    <FormShell
      variant="page"
      title={program ? tr('Nouveau programme') : tr('Nouveau projet')}
      onClose={() => (window.location.hash = '#/projets')}
      validate={validate}
      onSubmit={() => create.mutateAsync()}
      // Le succès change d'écran (onSuccess de la mutation) : rien à fermer
      onDone={() => undefined}
      submitLabel={program ? tr('Créer le programme') : tr('Créer le projet')}
    >
        {!proposal && (
          <Segmented
            label={tr('Créer')}
            value={kind}
            options={[
              ['project', tr('Un projet')],
              ['program', tr('Un programme')],
            ]}
            onChange={setKind}
          />
        )}
        <div>
          <Field name="name" label={program ? tr('Nom du programme') : tr('Nom du projet')} required>
          {(id, hint, invalid) => (
            <Input
              id={id}
              aria-describedby={hint}
              aria-invalid={invalid}
              ref={mobile ? undefined : focusQuietly}
              value={form.name}
              maxLength={200}
              placeholder={program ? tr('Par exemple : Programme de transformation numérique') : tr('Par exemple : Rénovation de la médiathèque')}
              onChange={(e) => set({ name: e.target.value })}
              className="text-[length:var(--sl-panel-title)]"
            />
          )}
        </Field>
        </div>
        <Field name="objective" label={tr('Description et objectif')} hint={tr('Facultatif : à quoi sert ce projet, en une ou deux phrases. Modifiable ensuite sur la page du projet.')}>
          {(id, hint, invalid) => (
            <Textarea
              id={id}
              aria-describedby={hint}
              aria-invalid={invalid}
              rows={2}
              maxLength={2000}
              value={form.objective}
              onChange={(e) => set({ objective: e.target.value })}
            />
          )}
        </Field>
        {source && (
          <Checkbox label={<>{tr('Garder ce document dans le projet')} <span className="font-medium text-ink">({source.name})</span></>} checked={keep} onChange={setKeep} />
        )}
        {!program && <p className="m-0 flex flex-wrap items-center gap-x-2 text-muted">
          <span>{tr('Modèle : {name}', { name: template.name })}</span>
          <span aria-hidden="true">·</span>
          <button type="button" className="sl-link" aria-expanded={choosing} onClick={() => setChoosing((c) => !c)}>{tr('changer')}</button>
        </p>}
        {choosing && !program && (
          <section aria-label={tr('Modèle')} role="radiogroup" className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,210px),1fr))] gap-3">
            {templates.map((t) => (
              <TemplateCard key={t.id} t={t} selected={t.id === template.id} onPick={() => onPick(t.id)} />
            ))}
          </section>
        )}

        <Detail label={tr('Détails : rattachement, équipe, dates, visibilité')} defaultOpen={!canTop} bare className="rounded-ui-sm border border-line px-4 py-2">
        {canTop && options.parents.length > 0 && (
          <Segmented
            label={tr('Rattachement')}
            value={where}
            options={[
              ['top', program ? tr('Programme du portefeuille') : tr('Projet du portefeuille')],
              ['sub', program ? tr('Sous-programme') : tr('Sous-projet')],
            ]}
            onChange={setWhere}
          />
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          {where === 'top' ? (small && options.portfolios.length <= 1 ? null : (
            <Field
              name="portfolio_id"
              label={tr('Portefeuille')}
              // Sans direction, le projet tombe dans « Non renseigné » de la vue d'ensemble (audit administrateur, C27)
              hint={!small && options.portfolios.find((p) => p.id === form.portfolio_id && !p.org_unit) ? tr('Ce portefeuille n’est rattaché à aucune direction : rattachez-le dans Réglages › Référentiels, sinon la vue d’ensemble classe ses projets en « Non renseigné ».') : undefined}
            >
              {(id, hint, invalid) => (
                <Combobox id={id} aria-describedby={hint} aria-invalid={invalid} aria-label={tr('Portefeuille')} value={form.portfolio_id} onChange={(v) => set({ portfolio_id: v })} options={options.portfolios.map((p) => ({ id: p.id, label: p.name, hint: p.org_unit?.name }))} recentKey="portfolio" />
              )}
            </Field>
          )) : (
            <Field name="parent_id" label={tr('Sous-projet de')}>
              {(id, hint, invalid) => (
                <Combobox id={id} aria-describedby={hint} aria-invalid={invalid} aria-label={tr('Sous-projet de')} value={form.parent_id} onChange={(v) => set({ parent_id: v })} options={options.parents.map((p) => ({ id: p.id, label: p.name }))} recentKey="project" />
              )}
            </Field>
          )}
          {options.teams.length > 0 && (
            <Field name="team_id" label={tr('Équipe (contributrice)')} hint={tr('Facultatif : elle rejoint l\'équipe du projet')}>
              {(id, hint, invalid) => (
                <Combobox id={id} aria-describedby={hint} aria-invalid={invalid} aria-label={tr('Équipe (contributrice)')} value={form.team_id} onChange={(v) => set({ team_id: v })} options={[{ id: '', label: tr('Aucune pour l\'instant') }, ...options.teams.map((t) => ({ id: t.id, label: t.name }))]} recentKey="team" />
              )}
            </Field>
          )}
          <Field name="start_date" label={tr('Début')}>
            {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="date" value={form.start_date} onChange={(e) => set({ start_date: e.target.value })} />}
          </Field>
          <Field name="end_date" label={tr('Fin prévue')} hint={tr('{weeks} semaine{v}, jusqu\'au {day}', { weeks, v: weeks > 1 ? 's' : '', day: day(form.end_date) })}>
            {(id, hint, invalid) => (
              <Input
                id={id}
                aria-describedby={hint}
                aria-invalid={invalid}
                type="date"
                value={form.end_date}
                min={form.start_date}
                onChange={(e) => {
                  setEndTouched(true)
                  set({ end_date: e.target.value })
                }}
              />
            )}
          </Field>
          {options.types.length > 0 && (
            <Field name="type_id" label={tr('Type')}>
              {(id, hint, invalid) => (
                <Select id={id} aria-describedby={hint} aria-invalid={invalid} value={form.type_id} onChange={(e) => set({ type_id: e.target.value })}>
                  <option value="">{where === 'sub' ? tr('Celui du projet parent') : tr('Non précisé')}</option>
                  {options.types.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          )}
          <Field name="visibility" label={tr('Visibilité')} hint={visibilityMeaning[form.visibility]}>
            {(id, hint, invalid) => (
              <Select id={id} aria-describedby={hint} aria-invalid={invalid} value={form.visibility} onChange={(e) => set({ visibility: e.target.value as Visibility })}>
                {(['open', 'restricted', 'confidential'] as const).map((v) => (
                  <option key={v} value={v}>
                    {visibilityLabel[v]}
                  </option>
                ))}
              </Select>
            )}
          </Field>
        </div>
        </Detail>
        {/* En préparation (rc.27, option B) : monté d'abord, hors des totaux, lancé ensuite */}
        <Checkbox
          name="draft"
          checked={form.draft}
          onChange={(draft) => set({ draft })}
          label={small ? tr('Le monter d’abord : en préparation, il reste hors des totaux ; vous le lancerez ensuite.') : tr('Le monter d’abord : en préparation, il n’entre pas dans les totaux du portefeuille ; vous le lancerez ensuite.')}
        />
        {/* Agile à l'échelle dès la création (0.8.2) : coupé hors taille Portefeuille */}
        {program && !hidden.has('agile_scale') && (
          <Checkbox
            name="agile_scale"
            checked={scaled}
            onChange={setScaled}
            label={tr('Agile à l’échelle : ses équipes Scrum et Kanban suivront une cadence commune, à partir de son début (réglable ensuite).')}
          />
        )}
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-muted">
            {program
              ? tr('Un programme n’a ni planning ni budget propres : ses projets font sa synthèse. Ajoutez-les ensuite par le bouton +. Vous en devenez responsable.')
              : template.detailed
              ? tr('Le planning « {name} » est généré entre ces deux dates ; vous en devenez responsable.', { name: template.name })
              : tr('Suivi global : jalons de lancement, de revue et de bilan ; vous en devenez responsable.')}
          </span>
        </div>
    </FormShell>
  )
}

/** Nouveau projet (parcours P2) : un modèle, un nom, des dates. Moins d'une minute. */
export function NewProjectPage() {
  const options = useQuery({ queryKey: ['create-options'], queryFn: api.create.options })
  // Modèle choisi par la personne ; sans choix, un défaut adapté à la taille de l'organisation
  const [chosenId, setTemplateId] = useState<string | null>(null)
  const [proposal, setProposal] = useState<ProjectProposal | null>(null)
  const [document, setDocument] = useState<File | null>(null)
  const o = options.data
  const isAdmin = Boolean(useMe().data?.is_admin)
  const gate = o ? createGate(o, isAdmin) : null
  // Taille Équipe : sprints masqués, le modèle Scrum mènerait à des vues « non activées » (audit du 16/11)
  const hidden = useHidden(useMe().data)
  const templates = templatesFor(o?.templates ?? [], hidden)
  const templateId = chosenId ?? defaultTemplateId(templates, hidden)
  const template = templates.find((t) => t.id === templateId) ?? templates[0]

  return (
    <div className="flex flex-col gap-6">
      <ScreenHeader title={tr('Nouveau projet')}>
        {gate !== 'no-rights' && gate !== 'no-portfolio' && <p className="m-0 max-w-3xl text-muted">{tr('Choisissez un modèle : phases, tâches et jalons sont générés entre vos dates, prêts à ajuster dans le Gantt. Vous avez déjà un planning ?')}{' '}<a href="#/import" className="text-accent underline">{tr('Importez-le depuis Excel')}</a>
          .
        </p>}
      </ScreenHeader>
      {!o && (
        <QueryState query={options} shape="block" fallback={tr('Le formulaire ne s’est pas chargé.')}>
          {() => null}
        </QueryState>
      )}
      {o && gate === 'no-portfolio' && (
        <Card className="flex flex-col gap-2 p-5">
          <p className="m-0 font-semibold">{tr('Créez d’abord un portefeuille')}</p>
          <p className="m-0 text-muted">{tr('Un projet se range dans un portefeuille, et votre organisation n’en a pas encore. Créez-le dans les Réglages, puis revenez ici.')}</p>
          <a href="#/parametrage" className="sl-link w-fit">{tr('Ouvrir les Réglages')}</a>
        </Card>
      )}
      {o && gate === 'no-rights' && (
        <Card className="flex flex-col gap-2 p-5">
          <p className="m-0">{tr('Vos droits ne permettent pas encore de créer un projet. Un pilote ou l\'administrateur peut vous donner le rôle de responsable sur un portefeuille, ou créer le projet et vous en confier la responsabilité.')}</p>
          <a href="#/demandes" className="sl-link w-fit">{tr('Proposer un projet par une demande')}</a>
        </Card>
      )}
      {o && template && (o.portfolios.length > 0 || o.parents.length > 0) && (
        <>
          {o.portfolios.length === 0 && (
            <p className="m-0 max-w-3xl text-muted">
              {tr('Vous pouvez créer un sous-projet sous un programme ou un projet encore vide. Un nouveau projet du portefeuille passe par une demande, que son pilote arbitre :')}{' '}
              <a href="#/demandes" className="text-accent underline">{tr('proposer un projet')}</a>.
            </p>
          )}
          <FromDocument
            proposal={proposal}
            onProposal={(p, file) => {
              setProposal(p)
              setDocument(file)
              setTemplateId(p.template_id)
            }}
          />
          <Form options={o} template={template} templates={templates} onPick={setTemplateId} proposal={proposal} source={document} />
        </>
      )}
    </div>
  )
}

/** Partir d'un document (note de cadrage, cahier des charges) : l'IA pré-remplit, rien n'est créé. */
function FromDocument({ proposal, onProposal }: { proposal: ProjectProposal | null; onProposal: (p: ProjectProposal, file: File) => void }) {
  const ai = useQuery(aiStatusQuery)
  const extract = useMutation({
    mutationFn: async (file: File) => ({ proposal: await api.ai.extractProject(file), file }),
    onSuccess: ({ proposal: p, file }) => {
      onProposal(p, file)
      toast.success(tr('Fiche pré-remplie : relisez-la avant de créer le projet'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (!ai.data?.enabled) return null
  return (
    <Card className="flex flex-col gap-3 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-col gap-0.5">
          <span className="font-semibold">{tr('Partir d’un document')}</span>
          <span className="text-muted">{tr('Note de cadrage, cahier des charges, courriel : texte, Word ou PDF. L’assistant pré-remplit la fiche ; vous relisez et créez.')}</span>
        </div>
        <label className="cursor-pointer rounded-ui-sm border border-line px-3 py-2 font-semibold hover:border-line-strong">
          {extract.isPending ? tr('Lecture du document…') : tr('Choisir un document')}
          <input
            type="file"
            accept=".txt,.md,.docx,.pdf"
            className="sr-only"
            disabled={extract.isPending}
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) extract.mutate(file)
              e.target.value = ''
            }}
          />
        </label>
      </div>
      {proposal && (
        <div className="flex flex-col gap-1.5 rounded-ui-sm bg-sunken px-4 py-3">
          <span>{tr('D’après')}{' '}<strong>{proposal.source}</strong>{' '}{tr(': {length} jalon(s) et {length2} risque(s) seront ajoutés à la création{v}.', { length: proposal.milestones.length, length2: proposal.risks.length, v: proposal.budget_planned != null ? tr(', budget prévu {format} €', { format: new Intl.NumberFormat(locale()).format(proposal.budget_planned) }) : '' })}</span>
          {proposal.objective && <span className="text-muted">{tr('Description et objectif : {objective}', { objective: proposal.objective })}</span>}
          {proposal.notes && <span className="text-muted">{tr('À vérifier : {notes}', { notes: proposal.notes })}</span>}
        </div>
      )}
    </Card>
  )
}
