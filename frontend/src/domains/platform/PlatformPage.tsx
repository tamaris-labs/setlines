import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMe } from '../../lib/session'
import { Suspense, useEffect, useState } from 'react'

import { api, type PlatformBackups, type ProductRoadmapItem, type RoadmapStatus, type SecurityNote, type PlatformTenant, type PlatformTenantInput } from '../../api'
import { cn } from '../../lib/cn'
import { ConsoleAntivirus } from './ConsoleAntivirus'
import { ConsoleControl, ConsoleOperations } from './ConsoleOperations'
import { ConsoleMaintenance } from './ConsoleMaintenance'
import { ConsoleActions, ConsoleActivity, ConsoleFeedback, ConsoleSessions } from './ConsoleSupervision'
import { ConsoleMachine } from './ConsoleMachine'
import { ConsoleSuivi } from './ConsoleSuivi'
import { Badge } from '../../components/ui/Badge'
import { Button, linkButton } from '../../components/ui/Button'
import { askConfirm } from '../../components/ui/confirm'
import { Card, CardHeader } from '../../components/ui/Card'
import { attention } from '../../lib/contacts'
import { revealId } from '../../lib/hashTarget'
import { Checkbox, Field, Input, Select } from '../../components/ui/Field'
import { FormGrid, FormShell } from '../../components/ui/FormShell'
import type { Issue } from '../../lib/apiError'
import { toast } from '../../components/ui/toast'
import { day } from '../../lib/format'
import { ago } from '../../lib/security'
import { PRESET_HINT, PRESET_LABEL, PRESETS, defaultPreset, type Preset } from '../../lib/modules'
import { mailto } from '../../lib/contacts'
import { daysLeft, extended, trialsByDeadline } from '../../lib/trials'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { DATASETS, type DatasetId } from '../../lib/datasets'
import { pro } from '../../lib/extensions'
import { locale, tr } from '../../lib/i18n'

const empty: PlatformTenantInput = { name: '', sector: 'public', admin_email: '', admin_name: '', admin_title: '' }

/**
 * Plateforme · Organisations : l'opérateur crée les espaces des communes, les suspend et les
 * supprime. La console ne montre que des compteurs : jamais le contenu d'une organisation.
 */
export function PlatformPage() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['platform'], queryFn: api.platform.tenants })
  const { data: me } = useMe()
  const [creating, setCreating] = useState(false)
  // Essai créé depuis une demande du site (rc.19) : champs préremplis
  const [draft, setDraft] = useState<PlatformTenantInput>(empty)
  const [link, setLink] = useState<{ name: string; url: string } | null>(null)
  const [suspending, setSuspending] = useState<PlatformTenant | null>(null)
  const [deleting, setDeleting] = useState<PlatformTenant | null>(null)
  const [quotas, setQuotas] = useState<PlatformTenant | null>(null)
  const [loading, setLoading] = useState<PlatformTenant | null>(null)
  const [clearing, setClearing] = useState<PlatformTenant | null>(null)
  const refresh = () => qc.invalidateQueries({ queryKey: ['platform'] })
  const onError = (e: Error) => toast.error(e.message)
  const resume = useMutation({ mutationFn: api.platform.resume, onSuccess: (t) => (refresh(), toast.success(tr('{name} est réactivée', { name: t.name }))), onError })
  const list = query.data ?? []
  const active = list.filter((t) => !t.suspended_at).length
  return (
    <div className="flex flex-col gap-5">
      <ScreenHeader
        title={tr('Console de la plateforme')}
        primary={{ label: tr('Nouvelle organisation'), onSelect: () => (setDraft(empty), setCreating(true)) }}
        note={tr('Réservée à l’équipe d’exploitation, jamais visible depuis une démonstration. Les organisations hébergées, leurs quotas, les retours et le journal de sécurité publié ; les prospects et la démonstration sur demande sont dans la Console Setlines. Le contenu des organisations reste invisible d’ici.')}
      />
      {me?.platform_read_only && <p className="m-0 rounded-ui-sm bg-sunken px-4 py-3">{tr('Console en lecture seule : vous auditez, rien ne peut être changé depuis ce compte.')}</p>}
      <ConsoleAttention />
      <ConsoleOverview />
      <div id="console-machine" className="rounded-ui">
        <ConsoleMachine />
      </div>
      <ConsoleAntivirus />
      <ConsoleOperations />
      <ConsoleMaintenance />
      <ConsoleControl />
      <div id="console-essais" className="rounded-ui">
        <ConsoleTrials tenants={list} onChanged={refresh} />
      </div>
      <ConsoleActivity />
      <ConsoleDemoUsage />
      {pro.GroupsPlatformPanel && <Suspense fallback={null}><pro.GroupsPlatformPanel /></Suspense>}
      <Card>
        <CardHeader title={`${list.length} organisation${list.length > 1 ? 's' : ''}`} subtitle={`${active} active${active > 1 ? 's' : ''}`} />
        <QueryState query={query} shape="table" fallback={tr('Les organisations ne se sont pas chargées.')}>
          {() => (
        <div role="region" tabIndex={0} aria-label={tr('Organisations, défilant')} className="overflow-x-auto">
          <table className="sl-table w-full min-w-[760px] border-collapse">
            <caption className="sr-only">{tr('Organisations')}</caption>
            <thead>
              <tr className="text-left text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase">
                <th className="border-t border-line px-5 py-2.5 font-normal">{tr('Organisation')}</th>
                <th className="border-t border-line px-3 py-2.5 font-normal">{tr('Administration')}</th>
                <th className="border-t border-line px-3 py-2.5 font-normal">{tr('Personnes')}</th>
                <th className="border-t border-line px-3 py-2.5 font-normal">{tr('Projets')}</th>
                <th className="border-t border-line px-3 py-2.5 font-normal">{tr('Activité')}</th>
                <th className="border-t border-line px-5 py-2.5 font-normal" />
              </tr>
            </thead>
            <tbody>
              {list.map((t) => (
                <tr key={t.id}>
                  <td className="border-t border-line px-5 py-2.5">
                    <div className="flex flex-col">
                      <span className="font-medium">
                        {t.name}{' '}
                        {t.suspended_at && (
                          <Badge tone="rough" className="ml-1">{tr('Suspendue')}</Badge>
                        )}
                      </span>
                      <span className="text-[length:var(--sl-text-small)] text-muted">
                        {t.sector === 'public' ? tr('Secteur public') : tr('Secteur privé')}
                        {t.preset && t.preset in PRESET_LABEL ? tr(' · taille {PRESET_LABEL}', { PRESET_LABEL: PRESET_LABEL[t.preset as Preset] }) : t.preset === 'personnalise' ? tr(' · fonctions personnalisées') : ''}
                        {t.created_at && tr(' · créée le {day}', { day: day(t.created_at) })}
                        {t.suspended_reason && ` · ${t.suspended_reason}`}
                        {t.is_demo && tr(' · démonstration publique')}
                        {t.is_trial && tr(' · organisation d’essai')}
                        {t.expires_at && tr(' · accès jusqu’au {day}', { day: day(t.expires_at) })}
                      </span>
                    </div>
                  </td>
                  <td className="border-t border-line px-3 py-2.5 text-[length:var(--sl-text-small)]">{t.admins.join(', ') || <span className="text-rough">{tr('Aucune')}</span>}</td>
                  <td className="border-t border-line px-3 py-2.5">
                    {t.members}
                    {t.max_members ? <span className="text-muted"> / {t.max_members}</span> : null}
                    <span className="block text-[length:var(--sl-text-min)] text-muted">{tr('{v} Mo{v2}', { v: t.storage_mb ?? 0, v2: t.max_storage_mb ? ` / ${t.max_storage_mb}` : '' })}</span>
                  </td>
                  <td className="border-t border-line px-3 py-2.5">{t.projects}</td>
                  <td className="border-t border-line px-3 py-2.5 text-muted">
                    {t.last_activity ? ago(t.last_activity) : tr('Jamais')}
                    <span className="block text-[length:var(--sl-text-min)]">{tr('Assistant : {v} questions en 30 jours{v2}', { v: t.ai_questions ?? 0, v2: t.ai_own_settings ? tr(' · réglages de l’organisation') : t.ai_monthly_questions != null ? tr(' · plateforme, {ai_monthly_questions} par mois', { ai_monthly_questions: t.ai_monthly_questions }) : '' })}</span>
                    {t.sample_dataset && <span className="block text-[length:var(--sl-text-min)]">{tr('Jeu d’exemple : {v}', { v: DATASET_LABEL[t.sample_dataset] ?? t.sample_dataset })}</span>}
                  </td>
                  <td className="border-t border-line px-5 py-2.5">
                    <div className="flex justify-end gap-1">
                      {t.suspended_at ? (
                        <>
                          <a className={linkButton('secondary', 'sm')} href={api.platform.exportUrl(t.id)} download>{tr('Exporter')}</a>
                          <Button size="sm" variant="secondary" disabled={resume.isPending} onClick={() => resume.mutate(t.id)}>{tr('Réactiver')}</Button>
                          <Button size="sm" variant="danger" onClick={() => setDeleting(t)}>{tr('Supprimer')}</Button>
                        </>
                      ) : (
                        <>
                          {t.can_load && (
                            <Button size="sm" variant="ghost" onClick={() => setLoading(t)}>{tr('Charger un jeu')}</Button>
                          )}
                          {t.sample_dataset && !t.is_demo && (
                            <Button size="sm" variant="ghost" onClick={() => setClearing(t)}>{tr('Vider')}</Button>
                          )}
                          <Button size="sm" variant="ghost" onClick={() => setQuotas(t)}>{tr('Quotas')}</Button>
                          <Button size="sm" variant="ghost" onClick={() => setSuspending(t)}>{tr('Suspendre')}</Button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
          )}
        </QueryState>
      </Card>
      <CreateDialog
        initial={draft}
        open={creating}
        onClose={() => setCreating(false)}
        onCreated={(name, url) => {
          refresh()
          setCreating(false)
          if (url) setLink({ name, url })
          else toast.success(tr('{name} : l’administrateur a reçu son lien par courriel', { name }))
        }}
      />
      {link && (
        <FormShell
          variant="center"
          open
          dirty={false}
          onClose={() => setLink(null)}
          title={tr('Lien de première connexion')}
          description={tr('Aucun courriel n’a pu partir (serveur d’envoi non configuré). Transmettez ce lien à l’administrateur de {name} : il est valable une seule fois et pour peu de temps.', { name: link.name })}
          extra={<Button variant="secondary" onClick={() => void navigator.clipboard.writeText(link.url).then(() => toast.success(tr('Lien copié')))}>{tr('Copier')}</Button>}
        >
          <Input readOnly value={link.url} aria-label={tr('Lien de connexion')} onFocus={(e) => e.currentTarget.select()} />
        </FormShell>
      )}
      <SuspendDialog tenant={suspending} onClose={() => setSuspending(null)} onDone={refresh} />
      <DeleteDialog tenant={deleting} onClose={() => setDeleting(null)} onDone={refresh} />
      <QuotasDialog tenant={quotas} onClose={() => setQuotas(null)} onDone={refresh} />
      <LoadDatasetDialog tenant={loading} onClose={() => setLoading(null)} onDone={refresh} />
      <ClearDatasetDialog tenant={clearing} onClose={() => setClearing(null)} onDone={refresh} />
      <ConsoleFeedback />
      <ConsoleActions />
      <ConsoleSessions />
      <ConsoleSuivi />
      <ConsoleLegacyPublished />
    </div>
  )
}

/** Suivi des essais : l'échéance d'abord, pour prolonger ou clore à temps. */
function ConsoleTrials({ tenants, onChanged }: { tenants: PlatformTenant[]; onChanged: () => void }) {
  const extend = useMutation({
    mutationFn: (t: PlatformTenant) =>
      api.platform.quotas(t.id, { max_members: t.max_members ?? null, max_storage_mb: t.max_storage_mb ?? null, expires_at: extended(t.expires_at!, 30), ai_monthly_questions: t.ai_monthly_questions ?? null }),
    onSuccess: (t) => {
      toast.success(tr('{name} : accès prolongé de 30 jours', { name: t.name }))
      onChanged()
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const trials = trialsByDeadline(tenants)
  return (
    <Card>
      <CardHeader title={tr('Essais à durée limitée')} subtitle={tr('La plus proche échéance d’abord. À l’échéance, l’accès se ferme ; les données restent jusqu’à leur suppression.')} />
      {!trials.length && <p className="m-0 px-5 pb-4 text-muted">{tr('Aucun essai à durée limitée.')}</p>}
      <ul className="m-0 flex list-none flex-col p-0">
        {trials.map((t) => {
          const left = daysLeft(t.expires_at!)
          return (
            <li key={t.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line px-5 py-2">
              <span className="min-w-0 flex-1 font-medium">{t.name}</span>
              <span className="text-[length:var(--sl-text-small)] text-muted">{tr('{members} personnes · {v}', { members: t.members, v: t.last_activity ? `actif ${ago(t.last_activity)}` : tr('jamais connecté') })}{!!t.ai_questions && tr(' · {ai_questions} questions à l’assistant', { ai_questions: t.ai_questions })}
              </span>
              <Badge tone={left <= 0 ? 'rough' : left <= 7 ? 'swell' : 'calm'}>{left <= 0 ? tr('Échu') : tr('{left} j restants', { left })}</Badge>
              {t.admins[0] && (
                <a className={linkButton('ghost', 'sm')} href={mailto(t.admins[0], `Votre essai de Setlines : ${t.name}`)}>{tr('Écrire')}</a>
              )}
              <Button size="sm" variant="ghost" disabled={extend.isPending} onClick={() => extend.mutate(t)}>{tr('Prolonger de 30 jours')}</Button>
            </li>
          )
        })}
      </ul>
    </Card>
  )
}

/** La démonstration publique : des totaux relevés chaque nuit, aucun pistage des visiteurs. */
function ConsoleDemoUsage() {
  const q = useQuery({ queryKey: ['platform', 'demo-usage'], queryFn: api.platform.demoUsage })
  const rows = q.data ?? []
  return (
    <Card>
      <CardHeader title={tr('Démonstration publique')} subtitle={tr('Les totaux de chaque journée, relevés avant la remise à zéro de la nuit : la journée en cours n’y figure pas encore.')} />
      {!rows.length && <p className="m-0 px-5 pb-4 text-muted">{tr('Aucun relevé pour l’instant.')}</p>}
      <ul className="m-0 flex list-none flex-col p-0">
        {rows.slice(0, 14).map((r) => (
          <li key={r.day} className="flex flex-wrap items-baseline gap-x-3 border-t border-line px-5 py-2">
            <span className="font-medium">{day(r.day)}</span>
            <span className="text-[length:var(--sl-text-small)] text-muted">{tr('{sessions} profils ouverts · {questions} questions · {toLocaleString} jetons', { sessions: r.sessions, questions: r.questions, toLocaleString: r.tokens.toLocaleString(locale()) })}{Object.keys(r.testers).length > 0 && ` · ${Object.entries(r.testers).map(([name, n]) => `${name} (${n})`).join(', ')}`}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  )
}

function CreateDialog({
  initial,
  open,
  onClose,
  onCreated,
}: {
  initial: PlatformTenantInput
  open: boolean
  onClose: () => void
  onCreated: (name: string, link: string | null) => void
}) {
  const [form, setForm] = useState<PlatformTenantInput>(initial)
  useEffect(() => {
    if (open) setForm(initial)
  }, [open, initial])
  const set = (patch: Partial<PlatformTenantInput>) => setForm((f) => ({ ...f, ...patch }))
  const validate = (): Issue[] => {
    const issues: Issue[] = []
    if (form.name.trim().length < 2) issues.push({ field: 'name', text: tr('Le nom de l’organisation est à renseigner') })
    if (form.admin_name.trim().length < 2) issues.push({ field: 'admin_name', text: tr('Le nom de l’administrateur est à renseigner') })
    if (!form.admin_email.trim()) issues.push({ field: 'admin_email', text: tr('L’adresse électronique de l’administrateur est à renseigner') })
    return issues
  }
  return (
    <FormShell
      variant="center"
      open={open}
      onClose={onClose}
      title={tr('Nouvelle organisation')}
      description={tr('Son administrateur reçoit un lien de connexion, puis ajoute son équipe et son paramétrage.')}
      submitLabel={tr('Créer l’organisation')}
      busyLabel={tr('Création…')}
      validate={validate}
      onSubmit={async () => {
        const out = await api.platform.create({ ...form, admin_title: form.admin_title || undefined })
        onCreated(out.tenant.name, out.link)
        setForm(empty)
      }}
    >
      <Field label={tr('Nom de l’organisation')} name="name" required>{(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} value={form.name} placeholder={tr('Commune de Saint-Exemple')} onChange={(e) => set({ name: e.target.value })} />}</Field>
      <Field label={tr('Secteur')} name="sector" hint={tr('Public : investissement et fonctionnement, montants TTC. Privé : CAPEX et OPEX, montants HT.')}>
        {(id, hint, invalid) => (
          <Select id={id} aria-describedby={hint} aria-invalid={invalid} value={form.sector} onChange={(e) => set({ sector: e.target.value as 'public' | 'private' })}>
            <option value="public">{tr('Public')}</option>
            <option value="private">{tr('Privé')}</option>
          </Select>
        )}
      </Field>
      <Field label={tr('Nombre de personnes (facultatif)')} name="headcount" hint={tr('Propose la taille : jusqu’à 20 personnes Équipe, jusqu’à 150 Structure, au-delà Portefeuille. Vide : selon le secteur. Le nombre n’est pas conservé.')}>
        {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="number" inputMode="numeric" min={1} max={1000000} value={form.headcount ?? ''} placeholder={tr('Par exemple 60')} onChange={(e) => set({ headcount: Number(e.target.value) || null })} />}
      </Field>
      <Field label={tr('Taille au départ')} name="preset" hint={PRESET_HINT[form.preset ?? defaultPreset(form.sector, form.headcount)] + tr(' Présélectionnée selon le nombre de personnes, sinon le secteur : Portefeuille pour une collectivité, Équipe pour une entreprise. L’administrateur peut la changer dans Réglages.')}>
        {(id, hint, invalid) => (
          <Select id={id} aria-describedby={hint} aria-invalid={invalid} value={form.preset ?? defaultPreset(form.sector, form.headcount)} onChange={(e) => set({ preset: e.target.value as Preset })}>
            {(Object.keys(PRESETS) as Preset[]).map((p) => (
              <option key={p} value={p}>
                {PRESET_LABEL[p]}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <Field label={tr('Données au départ')} name="dataset" hint={tr('Un jeu d’exemple se choisit ici, une fois pour toutes : il ne se mêle pas à de vraies données.')}>
        {(id, hint, invalid) => (
          <Select id={id} aria-describedby={hint} aria-invalid={invalid} value={form.dataset ?? ''} onChange={(e) => set(e.target.value ? { dataset: e.target.value as DatasetId, days: form.days ?? 30 } : { dataset: null, days: null })}>
            <option value="">{tr('Aucune : l’organisation part vide')}</option>
            {DATASETS.map((d) => <option key={d.id} value={d.id}>{tr(d.detail)}</option>)}
          </Select>
        )}
      </Field>
      {form.dataset && (
        <Field label={tr('Durée de l’accès (jours)')} name="days" hint={tr('À l’échéance, l’accès se ferme comme une suspension ; vous pouvez prolonger depuis la console.')}>
          {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="number" min={1} max={180} value={form.days ?? 30} onChange={(e) => set({ days: Number(e.target.value) || null })} />}
        </Field>
      )}
      <FormGrid>
        <Field label={tr('Administrateur')} name="admin_name" required>{(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} value={form.admin_name} placeholder={tr('Prénom Nom')} onChange={(e) => set({ admin_name: e.target.value })} />}</Field>
        <Field label={tr('Fonction (facultatif)')} name="admin_title">{(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} value={form.admin_title ?? ''} placeholder={tr('DSI')} onChange={(e) => set({ admin_title: e.target.value })} />}</Field>
      </FormGrid>
      <Field label={tr('Adresse électronique de l’administrateur')} name="admin_email" required>
        {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="email" value={form.admin_email} placeholder="dsi@commune.fr" onChange={(e) => set({ admin_email: e.target.value })} />}
      </Field>
    </FormShell>
  )
}

function SuspendDialog({ tenant, onClose, onDone }: { tenant: PlatformTenant | null; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState('')
  useEffect(() => setReason(''), [tenant])
  return (
    <>
      {tenant && (
        <FormShell
          variant="center"
          open
          onClose={onClose}
          title={tr('Suspendre {name}', { name: tenant.name })}
          description={tr('Plus personne ne peut s’y connecter et les sessions ouvertes sont fermées. Les données sont conservées ; vous pouvez réactiver à tout moment.')}
          submitLabel={tr('Suspendre l’organisation')}
          validate={() => (reason.trim().length >= 3 ? [] : [{ field: 'reason', text: tr('Le motif est à renseigner (3 caractères au moins)') }])}
          onSubmit={async () => {
            const t = await api.platform.suspend(tenant.id, reason.trim())
            toast.success(tr('{name} est suspendue', { name: t.name }))
            onDone()
          }}
        >
          <Field label={tr('Motif')} name="reason" required hint={tr('Inscrit au journal de l’organisation.')}>
            {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} value={reason} placeholder={tr('Fin du pilote')} onChange={(e) => setReason(e.target.value)} />}
          </Field>
        </FormShell>
      )}
    </>
  )
}

function DeleteDialog({ tenant, onClose, onDone }: { tenant: PlatformTenant | null; onClose: () => void; onDone: () => void }) {
  const [typed, setTyped] = useState('')
  useEffect(() => setTyped(''), [tenant])
  return (
    <>
      {tenant && (
        <FormShell
          variant="center"
          open
          onClose={onClose}
          title={tr('Supprimer {name}', { name: tenant.name })}
          description={tr('Définitif : projets, plannings, documents déposés, journal, et les comptes qui n’existaient que là. Remettez d’abord à l’organisation l’export complet de ses données.')}
          submitLabel={tr('Supprimer l’organisation')}
          destructive
          validate={() => (typed === tenant.name ? [] : [{ field: 'confirmation', text: tr('Tapez le nom exact de l’organisation') }])}
          onSubmit={async () => {
            // Confirmation : le nom tapé (contrôlé avant l'envoi)
            await api.platform.remove(tenant.id, typed)
            toast.success(tr('{name} est supprimée', { name: tenant.name }))
            onDone()
          }}
        >
          <Field label={tr('Tapez « {name} » pour confirmer', { name: tenant.name })} name="confirmation">{(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} value={typed} autoComplete="off" onChange={(e) => setTyped(e.target.value)} />}</Field>
        </FormShell>
      )}
    </>
  )
}

/** Accueil de la console (lot SK, rc.19) : ce qui demande l'attention aujourd'hui ; rien à faire, pas de carte. */
function ConsoleAttention() {
  const tenants = useQuery({ queryKey: ['platform'], queryFn: api.platform.tenants })
  const machine = useQuery({ queryKey: ['platform', 'machine'], queryFn: api.platform.machine })
  const items = attention({ tenants: tenants.data, machine: machine.data })
  if (!items.length) return null
  return (
    <Card>
      <CardHeader title={tr('À faire aujourd’hui')} />
      <ul className="m-0 flex list-none flex-col p-0">
        {items.map((i) => (
          <li key={i.key} className="border-t border-line">
            <button type="button" onClick={() => revealId(i.anchor)} className="flex w-full items-center justify-between gap-3 border-0 bg-transparent px-5 py-2.5 text-left text-ink hover:bg-sunken">
              <span>{i.text}</span>
              <Badge tone={i.tone}>{i.tone === 'rough' ? tr('Urgent') : i.tone === 'swell' ? tr('À faire') : tr('Info')}</Badge>
            </button>
          </li>
        ))}
      </ul>
    </Card>
  )
}

function ConsoleOverview() {
  const q = useQuery({ queryKey: ['platform', 'overview'], queryFn: api.platform.overview })
  const backups = useQuery({ queryKey: ['platform', 'backups'], queryFn: api.platform.backups })
  const o = q.data
  if (!o) return null
  const tile = (label: string, value: string, hint?: string) => (
    <div className="flex flex-col rounded-ui-sm bg-sunken px-3 py-2">
      <span className="text-[length:var(--sl-text-min)] text-muted">{label}</span>
      <span className="font-data text-[length:var(--sl-card-title)] font-semibold leading-tight">{value}</span>
      {hint && <span className="text-[length:var(--sl-text-min)] text-muted">{hint}</span>}
    </div>
  )
  return (
    <Card className="grid gap-2 p-4 sm:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-7">
      {tile(tr('Version'), o.version, o.build !== 'dev' ? `image ${o.build.slice(0, 7)}` : tr('développement'))}
      {tile(tr('Base de données'), o.database ? o.database.slice(0, 7) : '—', tr('dernière migration'))}
      {tile(tr('Organisations'), String(o.organisations), `${o.suspended} suspendue${o.suspended > 1 ? 's' : ''}`)}
      {tile(tr('Démonstrations'), String(o.demos), tr('publique ou prospect'))}
      {tile(tr('Personnes'), String(o.people))}
      {tile(tr('Stockage'), tr('{storage_mb} Mo', { storage_mb: o.storage_mb }), tr('{open_feedback} retour{v} à traiter', { open_feedback: o.open_feedback, v: o.open_feedback > 1 ? 's' : '' }))}
      {backups.data?.tracked && <BackupsTile b={backups.data} />}
    </Card>
  )
}

/** État des sauvegardes (rc.17) : le retard se voit, et l'absence de copie hors du serveur aussi. */
function BackupsTile({ b }: { b: PlatformBackups }) {
  const when = (iso: string) => new Date(iso).toLocaleString(locale(), { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
  return (
    <div className="flex flex-col rounded-ui-sm bg-sunken px-3 py-2">
      <span className="text-[length:var(--sl-text-min)] text-muted">{tr('Sauvegardes')}</span>
      <span className={cn('font-data text-[length:var(--sl-card-title)] font-semibold leading-tight', b.late && 'text-rough')}>{b.last_at ? when(b.last_at) : tr('Aucune')}</span>
      <span className="text-[length:var(--sl-text-min)] text-muted">
        {b.late && <span className="font-semibold text-rough">{tr('En retard.')}</span>}
        {b.archives !== null && tr('{archives} archive{v}{v2}. ', { archives: b.archives, v: b.archives > 1 ? 's' : '', v2: b.encrypted === false ? tr(', NON chiffrée') : '' })}
        {b.remote_at ? tr('Copie hors du serveur : {when}', { when: when(b.remote_at) }) : tr('Aucune copie hors du serveur relevée')}
      </span>
    </div>
  )
}

const DATASET_LABEL: Record<string, string> = { service: tr('Service numérique'), commune: tr('Commune') }

/** Un jeu d'exemple dans une organisation vide : le serveur refuse s'il y a déjà des données. */
function LoadDatasetDialog({ tenant, onClose, onDone }: { tenant: PlatformTenant | null; onClose: () => void; onDone: () => void }) {
  const [dataset, setDataset] = useState<DatasetId>('service')
  const hidden = dataset !== 'service' && tenant?.preset !== 'portefeuille'
  return (
    <>
      {tenant && (
        <FormShell
          variant="center"
          open
          onClose={onClose}
          title={tr('Charger un jeu · {name}', { name: tenant.name })}
          description={tr('Projets, personnes et structure fictifs. Vous pourrez tout retirer en vidant l’organisation ; ses réglages restent.')}
          submitLabel={tr('Charger le jeu')}
          busyLabel={tr('Chargement…')}
          onSubmit={async () => {
            const t = await api.platform.loadDataset(tenant.id, dataset)
            toast.success(tr('{name} : jeu d’exemple chargé', { name: t.name }))
            onDone()
          }}
        >
          <Field label={tr('Jeu d’exemple')} name="dataset" hint={hidden ? tr('Des fonctions sont masquées dans cette organisation : passez-la en taille Portefeuille pour tout voir.') : undefined}>
            {(id, hint, invalid) => (
              <Select id={id} aria-describedby={hint} aria-invalid={invalid} value={dataset} onChange={(e) => setDataset(e.target.value as DatasetId)}>
                {DATASETS.map((d) => <option key={d.id} value={d.id}>{tr(d.detail)}</option>)}
              </Select>
            )}
          </Field>
        </FormShell>
      )}
    </>
  )
}

function ClearDatasetDialog({ tenant, onClose, onDone }: { tenant: PlatformTenant | null; onClose: () => void; onDone: () => void }) {
  const [typed, setTyped] = useState('')
  useEffect(() => setTyped(''), [tenant])
  return (
    <>
      {tenant && (
        <FormShell
          variant="center"
          open
          onClose={onClose}
          title={tr('Vider {name}', { name: tenant.name })}
          description={tr('Définitif : le jeu d’exemple et tout ce qui a été ajouté depuis, projets et documents compris. Restent les personnes réelles et les réglages (assistant, connexion unique, canaux).')}
          submitLabel={tr('Vider l’organisation')}
          destructive
          validate={() => (typed === tenant.name ? [] : [{ field: 'confirmation', text: tr('Tapez le nom exact de l’organisation') }])}
          onSubmit={async () => {
            // Confirmation : le nom tapé (contrôlé avant l'envoi)
            const t = await api.platform.clearDataset(tenant.id, typed)
            toast.success(tr('{name} est vide', { name: t.name }))
            onDone()
          }}
        >
          <Field label={tr('Tapez « {name} » pour confirmer', { name: tenant.name })} name="confirmation">{(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} value={typed} autoComplete="off" onChange={(e) => setTyped(e.target.value)} />}</Field>
        </FormShell>
      )}
    </>
  )
}

function QuotasDialog({ tenant, onClose, onDone }: { tenant: PlatformTenant | null; onClose: () => void; onDone: () => void }) {
  const [members, setMembers] = useState('')
  const [storage, setStorage] = useState('')
  const [until, setUntil] = useState('')
  const [aiMonth, setAiMonth] = useState('')
  // Organisation d’essai (0.2.6) : jeux d’exemple et remise à zéro pour son administrateur
  const [trial, setTrial] = useState(false)
  useEffect(() => {
    setMembers(tenant?.max_members ? String(tenant.max_members) : '')
    setStorage(tenant?.max_storage_mb ? String(tenant.max_storage_mb) : '')
    setUntil(tenant?.expires_at ? tenant.expires_at.slice(0, 10) : '')
    setAiMonth(tenant?.ai_monthly_questions != null ? String(tenant.ai_monthly_questions) : '')
    setTrial(Boolean(tenant?.is_trial))
  }, [tenant])
  return (
    <>
      {tenant && (
        <FormShell
          variant="center"
          open
          onClose={onClose}
          title={tr('Quotas · {name}', { name: tenant.name })}
          description={tr('Vide : sans limite. Au-delà, l’organisation voit un message clair et ne peut plus ajouter de personne ou de fichier, ou poser de question.')}
          submitLabel={tr('Enregistrer les quotas')}
          onSubmit={async () => {
            await api.platform.quotas(tenant.id, {
              max_members: members ? Number(members) : null,
              max_storage_mb: storage ? Number(storage) : null,
              expires_at: until ? `${until}T23:59:00Z` : null,
              ai_monthly_questions: aiMonth === '' ? null : Number(aiMonth),
            })
            if (trial !== Boolean(tenant.is_trial)) await api.platform.setTrial(tenant.id, trial)
            toast.success(tr('Quotas enregistrés'))
            onDone()
          }}
        >
          <FormGrid>
            <Field label={tr('Personnes (aujourd’hui {members})', { members: tenant.members })} name="max_members">{(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="number" min={1} value={members} onChange={(e) => setMembers(e.target.value)} />}</Field>
            <Field label={tr('Stockage en Mo (aujourd’hui {v})', { v: tenant.storage_mb ?? 0 })} name="max_storage_mb">{(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="number" min={10} value={storage} onChange={(e) => setStorage(e.target.value)} />}</Field>
          </FormGrid>
          <Field label={tr('Fin de l’accès')} hint={tr('Pour une démonstration de prospect ou un pilote ; vide : sans échéance.')} name="expires_at">
            {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="date" value={until} onChange={(e) => setUntil(e.target.value)} />}
          </Field>
          {!tenant.is_demo && (
            <Checkbox
              name="is_trial"
              label={tr('Organisation d’essai')}
              hint={tr('Son administrateur charge et remet à zéro les jeux d’exemple (Paramétrage › Données), avec ou sans fin de l’accès.')}
              checked={trial}
              onChange={setTrial}
            />
          )}
          <Field
            label={tr('Questions par mois à l’assistant de la plateforme')}
            name="ai_monthly_questions"
            hint={tenant.ai_own_settings ? tr('Cette organisation a ses propres réglages : c’est sa dépense, cette limite ne s’y applique pas.') : tr('Sur l’essai hébergé : vide ou 0, l’assistant de la plateforme reste fermé pour cette organisation.')}
          >
            {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="number" min={0} value={aiMonth} onChange={(e) => setAiMonth(e.target.value)} />}
          </Field>
        </FormShell>
      )}
    </>
  )
}


const NOTE_KIND: Record<SecurityNote['kind'], string> = { securite: tr('Sécurité'), conformite: tr('Conformité'), 'mise-a-jour': tr('Mise à jour') }

const ROADMAP_LABEL: Record<RoadmapStatus, string> = { planned: tr('Prévu'), in_progress: tr('En cours'), released: tr('Livré') }

/**
 * Lot SB (rc.21.1, D2) : la feuille de route et le journal de sécurité publiés aux organisations
 * viennent du dépôt (backend/app/publie/), livrés avec chaque version. Les entrées saisies ici
 * avant restent lisibles dans l'Aide ; cette carte les montre pour les retirer une fois reprises.
 */
function ConsoleLegacyPublished() {
  const qc = useQueryClient()
  const road = useQuery({ queryKey: ['platform', 'roadmap'], queryFn: api.platform.roadmap })
  const notes = useQuery({ queryKey: ['platform', 'notes'], queryFn: api.platform.notes })
  const onError = (e: Error) => toast.error(e.message)
  const dropRoad = useMutation({ mutationFn: api.platform.removeRoadmap, onSuccess: (rows: ProductRoadmapItem[]) => qc.setQueryData(['platform', 'roadmap'], rows), onError })
  const dropNote = useMutation({ mutationFn: api.platform.removeNote, onSuccess: (rows: SecurityNote[]) => qc.setQueryData(['platform', 'notes'], rows), onError })
  const items = road.data ?? []
  const journal = notes.data ?? []
  if (!items.length && !journal.length) return null
  return (
    <Card>
      <CardHeader
        title={tr('Anciennes entrées publiées')}
        count={items.length + journal.length}
        subtitle={tr('La feuille de route et le journal de sécurité viennent désormais du dépôt, avec chaque version. Ces entrées saisies ici avant restent affichées dans l’Aide : retirez-les une fois reprises dans le dépôt, ou si elles sont périmées.')}
      />
      <ul className="m-0 flex list-none flex-col p-0">
        {items.map((r) => (
          <li key={r.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line px-5 py-2">
            <Badge>{ROADMAP_LABEL[r.status]}</Badge>
            <span className="font-medium">{r.title}</span>
            <span className="min-w-0 flex-1 text-[length:var(--sl-text-small)] text-muted">
              {r.horizon ? `${r.horizon} · ` : ''}
              {r.detail}
            </span>
            <Button size="sm" variant="ghost" disabled={dropRoad.isPending} onClick={async () => (await askConfirm(tr('Retirer « {title} » ?', { title: r.title }), tr('L’entrée disparaît de l’Aide. C’est définitif.'), tr('Retirer'))) && dropRoad.mutate(r.id)}>{tr('Retirer')}</Button>
          </li>
        ))}
        {journal.map((n) => (
          <li key={n.id} className="flex flex-wrap items-baseline gap-x-3 border-t border-line px-5 py-2">
            <Badge>{NOTE_KIND[n.kind]}</Badge>
            <span className="font-medium">{n.title}</span>
            <span className="min-w-0 flex-1 text-[length:var(--sl-text-small)] text-muted">
              {n.detail} · {day(n.published_on)}
              {n.version ? ` · ${n.version}` : ''}
            </span>
            <Button size="sm" variant="ghost" disabled={dropNote.isPending} onClick={async () => (await askConfirm(tr('Retirer « {title} » ?', { title: n.title }), tr('L’entrée disparaît de l’Aide. C’est définitif.'), tr('Retirer'))) && dropNote.mutate(n.id)}>{tr('Retirer')}</Button>
          </li>
        ))}
      </ul>
    </Card>
  )
}
