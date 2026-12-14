import { AssistedAccessCard } from '../../components/AssistedAccess'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type SecurityView, type SessionItem } from '../../api'
import { cn } from '../../lib/cn'
import { dateTime } from '../../lib/format'
import { burstLabel } from '../../lib/secondFactor'
import { ago, device, kindLabel, methodLabel, kindTone, type LoginKind } from '../../lib/security'
import { PasskeysCard } from '../../components/PasskeysCard'
import { SecondFactorCard } from '../../components/SecondFactorCard'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { Card, CardHeader, cardBox } from '../../components/ui/Card'
import { Select } from '../../components/ui/Field'
import { askConfirm } from '../../components/ui/confirm'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'
import { MyApiCard } from './MyApiCard'
import { MyStorageCard } from './MyStorageCard'

/** Une session ouverte : appareil, mode de connexion, dernière activité. */
function SessionRow({ s, showUser, onClose, busy }: { s: SessionItem; showUser?: boolean; onClose?: () => void; busy?: boolean }) {
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-line px-5 py-2.5">
      <div className="flex min-w-0 flex-1 flex-col">
        <span className="font-medium">
          {showUser && <>{s.user} · </>}
          {device(s.user_agent)}
          {s.current && (
            <Badge tone="accent" className="ml-2">{tr('Cet appareil')}</Badge>
          )}
        </span>
        <span className="text-[length:var(--sl-text-small)] text-muted">{tr('{v} · ouverte le {dateTime}{v2}', { v: methodLabel(s.method), dateTime: dateTime(s.created_at), v2: s.ip && ` · ${s.ip}` })}</span>
      </div>
      <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Active {ago}', { ago: ago(s.last_seen_at ?? s.created_at) })}</span>
      {onClose && !s.current && (
        <Button size="sm" variant="secondary" disabled={busy} onClick={onClose}>{tr('Fermer')}</Button>
      )}
    </li>
  )
}

/**
 * Réglages, onglet Sécurité : sessions ouvertes de l'organisation, journal des
 * connexions (conservé un an), échecs récents. Réservé à l'administration.
 */
export function SecurityPanel() {
  const qc = useQueryClient()
  const [days, setDays] = useState(30)
  const [only, setOnly] = useState<LoginKind | ''>('')
  const [all, setAll] = useState(false)
  const query = useQuery({
    queryKey: ['security', days],
    queryFn: () => api.security.view(days),
  })
  const revoke = useMutation({
    mutationFn: api.security.revoke,
    onSuccess: (v) => {
      qc.setQueryData(['security', days], v)
      toast.success(tr('Session fermée'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  /** Fermer la session d'une autre personne (B-39) : la confirmation la nomme, avec l'appareil */
  const askClose = async (s: SessionItem) => {
    const ok = await askConfirm(
      tr('Fermer la session de {name} ?', { name: s.user }),
      tr('Sur {device}, {name} devra se reconnecter ; une saisie non enregistrée sur cet appareil est perdue. Ses droits ne changent pas.', { name: s.user, device: device(s.user_agent) }),
      tr('Fermer la session'),
    )
    if (ok) revoke.mutate(s.id)
  }
  const v = query.data
  if (!v)
    return (
      <QueryState query={query} shape="block" fallback={tr('Le journal de sécurité ne s’est pas chargé.')}>
        {() => null}
      </QueryState>
    )
  const events = only ? v.events.filter((e) => e.kind === only) : v.events
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Stat label={tr('Sessions ouvertes')} value={v.sessions.length} />
        <Stat label={tr('Personnes connectées')} value={new Set(v.sessions.map((s) => s.user)).size} />
        <Stat label={tr('Échecs sur 24 heures')} value={v.failures_24h} alert={v.failures_24h >= 5} />
      </div>
      {(v.bursts?.length ?? 0) > 0 && (
        <div role="alert" className="flex flex-col gap-1 rounded-ui border border-rough/40 bg-rough/10 px-4 py-3">
          <strong className="text-rough">{tr('Rafales d’échecs de connexion')}</strong>
          <ul className="m-0 list-none p-0">
            {v.bursts?.slice(0, 6).map((b) => (
              <li key={`${b.scope}-${b.name}-${b.start}`}>
                {burstLabel(b)} <span className="text-muted">{tr('· à partir du {dateTime}', { dateTime: dateTime(b.start) })}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {v.certificate?.warn && (
        <div role="alert" className="rounded-ui border border-swell/40 bg-swell/10 px-4 py-3">
          <strong>{(v.certificate.days ?? 0) < 0 ? tr('Le certificat HTTPS a expiré') : tr('Le certificat HTTPS expire dans {days} jours', { days: v.certificate.days ?? 0 })}</strong>
          <span className="text-muted">{' · '}{tr('renouvelez-le avant l’expiration, sinon les navigateurs refuseront l’accès.')}</span>
        </div>
      )}
      {v.backup && v.backup.tracked !== false && v.backup.no_copy && (
        // A17 (0.2.3) : sans copie hors du serveur, une panne de disque emporte les sauvegardes avec lui
        <div role="alert" className="rounded-ui border border-swell/40 bg-swell/10 px-4 py-3">
          <strong>{tr('Aucune copie des sauvegardes ne sort du serveur')}</strong>
          <span className="text-muted">{' · '}{tr('une panne de disque perdrait aussi les sauvegardes : copiez-les ailleurs (partage réseau, rsync) ; voir le guide d’installation.')}</span>
        </div>
      )}
      {v.backup && v.backup.tracked === false && (
        // N25 : l'hébergement ne relève pas la sauvegarde ; on le dit plutôt que de se taire
        <div className={`${cardBox} px-4 py-3`}>
          <strong>{tr('Sauvegarde non relevée')}</strong>
          <span className="text-muted">{' · '}{tr('l’hébergement ne remonte pas l’état des sauvegardes : demandez-le à votre hébergeur.')}</span>
        </div>
      )}
      {v.backup && v.backup.tracked !== false && (
        // E24 : l'administration voit que ses données sont sauvegardées, sans aller à la console
        <div role={v.backup.late ? 'alert' : undefined} className={v.backup.late ? 'rounded-ui border border-rough/40 bg-rough/10 px-4 py-3' : `${cardBox} px-4 py-3`}>
          <strong className={v.backup.late ? 'text-rough' : undefined}>
            {v.backup.last_at ? tr('Dernière sauvegarde : {dateTime}', { dateTime: dateTime(v.backup.last_at) }) : tr('Aucune sauvegarde relevée')}
          </strong>
          <span className="text-muted">
            {' · '}
            {v.backup.late ? tr('en retard : prévenez l’hébergeur') : tr('à jour')}
            {v.backup.remote_at ? tr(' · copie hors du serveur : {dateTime}', { dateTime: dateTime(v.backup.remote_at) }) : tr(' · aucune copie hors du serveur relevée')}
          </span>
        </div>
      )}
      {v.second_factor && <SecondFactorPolicyCard policy={v.second_factor} rule={v.burst_rule} days={days} />}
      <AntivirusCard />
      <MacroFilesCard refused={Boolean(v.macro_files_refused)} days={days} />
      <AssistedAccessCard />
      <Card>
        <CardHeader title={tr('Sessions ouvertes')} subtitle={tr('Fermer une session déconnecte l’appareil concerné à sa prochaine action.')} />
        {v.sessions.length === 0 ? (
          <p className="m-0 px-5 pb-4 text-muted">{tr('Aucune session ouverte.')}</p>
        ) : (
          <ul className="m-0 list-none p-0">
            {(all ? v.sessions : v.sessions.slice(0, 8)).map((s) => (
              <SessionRow key={s.id} s={s} showUser busy={revoke.isPending} onClose={() => void askClose(s)} />
            ))}
          </ul>
        )}
        {v.sessions.length > 8 && (
          <div className="border-t border-line px-5 py-2.5">
            <Button size="sm" variant="ghost" onClick={() => setAll(!all)}>
              {all ? tr('Réduire') : tr('Afficher les {v} autres sessions', { v: v.sessions.length - 8 })}
            </Button>
          </div>
        )}
      </Card>
      <Card>
        <CardHeader
          title={tr('Journal des connexions')}
          subtitle={tr('Connexions, échecs, déconnexions et sessions fermées, avec l’adresse et l’appareil. Conservé un an.')}
          actions={
            <div className="flex flex-wrap gap-2">
              <Select aria-label={tr('Type d’évènement')} value={only} className="w-auto" onChange={(e) => setOnly(e.target.value as LoginKind | '')}>
                <option value="">{tr('Tout')}</option>
                {(Object.keys(kindLabel) as LoginKind[]).map((k) => (
                  <option key={k} value={k}>
                    {kindLabel[k]}
                  </option>
                ))}
              </Select>
              <Select aria-label={tr('Période')} value={String(days)} className="w-auto" onChange={(e) => setDays(Number(e.target.value))}>
                <option value="1">{tr('24 heures')}</option>
                <option value="7">{tr('7 jours')}</option>
                <option value="30">{tr('30 jours')}</option>
                <option value="365">{tr('Un an')}</option>
              </Select>
            </div>
          }
        />
        {events.length === 0 ? (
          <p className="m-0 px-5 pb-4 text-muted">{tr('Rien sur la période.')}</p>
        ) : (
          <ol className="m-0 list-none p-0">
            {events.map((e) => (
              <li key={e.id} className="flex flex-wrap items-center gap-x-3 gap-y-0.5 border-t border-line px-5 py-2">
                <Badge tone={kindTone[e.kind]}>{kindLabel[e.kind]}</Badge>
                <span className="min-w-0 flex-1">
                  <span className="font-medium">{e.name ?? tr('Adresse inconnue')}</span>
                  <span className="text-muted">
                    {e.method && ` · ${methodLabel(e.method)}`}
                    {e.detail && ` · ${e.detail}`}
                  </span>
                </span>
                <span className="text-[length:var(--sl-text-small)] text-muted">
                  {device(e.user_agent)}
                  {e.ip && ` · ${e.ip}`} · {dateTime(e.created_at)}
                </span>
              </li>
            ))}
          </ol>
        )}
      </Card>
    </div>
  )
}

/** Réglage de l'organisation (lot EK) : double facteur obligatoire pour l'administration. */
function SecondFactorPolicyCard({
  policy,
  rule,
  days,
}: {
  policy: NonNullable<SecurityView['second_factor']>
  rule: SecurityView['burst_rule']
  days: number
}) {
  const qc = useQueryClient()
  const set = useMutation({
    mutationFn: api.security.setSecondFactorPolicy,
    onSuccess: (r) => {
      void qc.invalidateQueries({ queryKey: ['security', days] })
      void qc.invalidateQueries({ queryKey: ['me'] })
      toast.success(r.admin_second_factor ? tr('Double facteur obligatoire pour l’administration') : tr('Double facteur facultatif'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const everyone = useMutation({
    mutationFn: api.security.setSecondFactorAll,
    onSuccess: (r) => {
      void qc.invalidateQueries({ queryKey: ['security', days] })
      toast.success(r.second_factor_all ? tr('Double facteur exigé de toute l’organisation, à la connexion suivante') : tr('Double facteur facultatif pour les personnes'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  return (
    <Card>
      <CardHeader
        title={tr('Double facteur des administrateurs')}
        subtitle={tr('Hors connexion unique, un administrateur saisit le code de son application d’authentification pour accéder aux réglages et à la gestion des personnes.')}
        actions={
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={policy.required} disabled={set.isPending || policy.exempt} onChange={(e) => set.mutate(e.target.checked)} />{tr('Obligatoire')}</label>
        }
      />
      <div className="flex flex-col gap-1 px-5 pb-4 text-muted">
        {policy.exempt ? (
          <span>{tr('La démonstration ne l’applique pas.')}</span>
        ) : policy.admins_without.length > 0 ? (
          <span>{tr('Sans double facteur : {join}.', { join: policy.admins_without.join(', ') })}</span>
        ) : (
          <span>{tr('Tous les administrateurs l’ont activé.')}</span>
        )}
        {!policy.exempt && (
          <label className="flex min-h-[var(--sl-target-min)] items-start gap-2 pt-2 text-ink">
            <input type="checkbox" className="mt-1" checked={Boolean(policy.everyone)} disabled={everyone.isPending} onChange={(e) => everyone.mutate(e.target.checked)} />
            <span>
              {tr('Exiger aussi de toute l’organisation')}
              <span className="block text-muted">
                {policy.everyone
                  ? tr('Exigé : les personnes sans double facteur ({n}) le mettent en place à leur connexion suivante. Les sessions en cours continuent ; la connexion unique en est dispensée.', { n: policy.members_without ?? 0 })
                  : tr('Désactivé par défaut. Activé, chaque personne sans double facteur le met en place à sa connexion suivante, avant tout autre écran.')}
              </span>
            </span>
          </label>
        )}
        {policy.evaluation && !policy.exempt && (
          <span>{tr('Installation d’évaluation : le double facteur est facultatif ; il sera exigé en production.')}</span>
        )}
        {rule && (
          <span>{tr('Alerte aux administrateurs à partir de {account} échecs pour un compte, ou {organisation} dans l’organisation, en {minutes} minutes.', { account: rule.account, organisation: rule.organisation, minutes: rule.minutes })}</span>
        )}
      </div>
    </Card>
  )
}

/**
 * Refus des fichiers à macros au dépôt (0.2.6) : désactivé par défaut. Le contenu des documents
 * Office, OpenDocument et des archives est lu ; un fichier qui porte des macros est refusé et le
 * refus consigné au journal. Indépendant de l'antivirus.
 */
function MacroFilesCard({ refused, days }: { refused: boolean; days: number }) {
  const qc = useQueryClient()
  const set = useMutation({
    mutationFn: api.security.setMacroFiles,
    onSuccess: (r) => {
      void qc.invalidateQueries({ queryKey: ['security', days] })
      toast.success(r.macro_files_refused ? tr('Fichiers à macros refusés au dépôt') : tr('Fichiers à macros acceptés au dépôt'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  return (
    <Card>
      <CardHeader
        title={tr('Fichiers à macros')}
        subtitle={tr('Refuse au dépôt les documents qui contiennent des macros (Word, Excel, PowerPoint, OpenDocument, y compris dans une archive). Les fichiers déjà déposés ne changent pas.')}
        actions={
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={refused} disabled={set.isPending} onChange={(e) => set.mutate(e.target.checked)} />{tr('Refuser')}</label>
        }
      />
      <p className="m-0 px-5 pb-4 text-muted">{refused ? tr('Activé : un fichier à macros est refusé, et le refus inscrit au journal.') : tr('Désactivé par défaut.')}</p>
    </Card>
  )
}

/**
 * Antivirus des fichiers déposés (lot RE) : désactivé par défaut ; activable seulement si le
 * serveur déclare un service d'analyse. Activé, un fichier infecté est refusé et consigné au
 * journal ; si l'analyse est indisponible, le dépôt est refusé (« réessayez »).
 */
function AntivirusCard() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['antivirus-setting'], queryFn: api.security.antivirus })
  const set = useMutation({
    mutationFn: api.security.setAntivirus,
    onSuccess: (s) => {
      qc.setQueryData(['antivirus-setting'], s)
      toast.success(s.enabled ? tr('Antivirus des fichiers activé') : tr('Antivirus des fichiers désactivé'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const s = q.data
  if (!s) return null
  return (
    <Card>
      <CardHeader
        title={tr('Antivirus des fichiers déposés')}
        subtitle={tr('Chaque fichier déposé, y compris par un lien de partage, est analysé avant d’être conservé ; un fichier infecté est refusé et noté au journal.')}
        actions={
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={s.enabled}
              disabled={set.isPending || (!s.available && !s.enabled)}
              onChange={(e) => set.mutate(e.target.checked)}
            />{tr('Activé')}</label>
        }
      />
      <p className="m-0 px-5 pb-4 text-muted">
        {!s.available
          ? tr('Non disponible sur ce serveur : l’hébergeur doit d’abord mettre en marche le service d’analyse.')
          : s.reachable === false
            ? tr('Service d’analyse injoignable pour l’instant : tant qu’il l’est, les dépôts sont refusés si l’antivirus est activé.')
            : s.enabled
              ? tr('Service d’analyse en marche. Si l’analyse devient indisponible, le dépôt est refusé et la personne invitée à réessayer.')
              : tr('Désactivé : les fichiers sont déposés sans analyse.')}
      </p>
    </Card>
  )
}

function Stat({ label, value, alert }: { label: string; value: number; alert?: boolean }) {
  return (
    <Card className="flex flex-col gap-0.5 px-5 py-3">
      <span className="text-[length:var(--sl-text-small)] text-muted">{label}</span>
      <span className={cn('text-[length:var(--sl-page-title)] font-display-style', alert && 'text-rough')}>{value}</span>
    </Card>
  )
}

/** « Mes sessions » : chacun voit où il est connecté et ferme ce qu'il ne reconnaît pas. */
export function MySessionsPage() {
  const qc = useQueryClient()
  const query = useQuery({
    queryKey: ['my-sessions'],
    queryFn: api.security.mine,
  })
  const close = useMutation({
    mutationFn: api.security.closeMine,
    onSuccess: (list) => {
      qc.setQueryData(['my-sessions'], list)
      toast.success(tr('Session fermée'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const closeAll = useMutation({
    mutationFn: async (list: SessionItem[]) => {
      let last = list
      for (const s of list.filter((x) => !x.current)) last = await api.security.closeMine(s.id)
      return last
    },
    onSuccess: (list) => {
      qc.setQueryData(['my-sessions'], list)
      toast.success(tr('Les autres appareils sont déconnectés'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const list = query.data ?? []
  const others = list.filter((s) => !s.current).length
  return (
    <div className="flex flex-col gap-4">
      {/* Un seul titre : celui de l'en-tête commun, dans la barre du haut (0.3.1, lot 2) */}
      <ScreenHeader
        title={tr('Mes sessions')}
        note={tr('Les appareils où vous êtes connecté. Un appareil que vous ne reconnaissez pas : fermez sa session et prévenez l’administration.')}
      />
      <Card>
        <CardHeader
          title={tr('{length} session{v} ouverte{v2}', { length: list.length, v: list.length > 1 ? 's' : '', v2: list.length > 1 ? 's' : '' })}
          actions={
            others > 0 && (
              <Button size="sm" variant="secondary" disabled={closeAll.isPending} onClick={() => closeAll.mutate(list)}>{tr('Fermer les autres sessions')}</Button>
            )
          }
        />
        <QueryState query={query} shape="list" fallback={tr('Les sessions ne se sont pas chargées.')}>
          {(sessions) => (
            <ul className="m-0 list-none p-0">
              {sessions.map((s) => (
                <SessionRow key={s.id} s={s} busy={close.isPending} onClose={() => close.mutate(s.id)} />
              ))}
            </ul>
          )}
        </QueryState>
      </Card>
      <PasskeysCard />
      <SecondFactorCard />
      <MyApiCard />
      <MyStorageCard />
    </div>
  )
}
