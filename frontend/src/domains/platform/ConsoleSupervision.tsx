import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type PlatformFeedbackRow } from '../../api'
import { day } from '../../lib/format'
import { ago } from '../../lib/security'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { Select } from '../../components/ui/Field'
import { askConfirm } from '../../components/ui/confirm'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'
import { NewTabHint } from '../../components/ui/NewTabHint'

const small = 'text-[length:var(--sl-text-small)] text-muted'

const FEEDBACK_STATE: Record<PlatformFeedbackRow['status'], string> = {
  new: tr('Nouveau'),
  triaged: tr('Qualifié'),
  sent: tr('Envoyé sur GitHub'),
  done: tr('Traité'),
  rejected: tr('Écarté'),
}

/** Retours de toutes les organisations (lot SE, point 15) : filtre par état, « Marquer traité ». */
export function ConsoleFeedback() {
  const qc = useQueryClient()
  const [state, setState] = useState<string>('new')
  const q = useQuery({ queryKey: ['platform', 'feedback', state], queryFn: () => api.platform.feedback(state || undefined) })
  const mark = useMutation({
    mutationFn: (f: PlatformFeedbackRow) => api.platform.setFeedbackStatus(f.id, 'done'),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['platform', 'feedback'] })
      toast.success(tr('Retour marqué traité'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const rows = q.data ?? []
  return (
    <Card>
      <CardHeader
        title={tr('Retours de toutes les organisations')}
        count={rows.length || undefined}
        subtitle={tr('Les plus récents ; le détail se lit dans l’organisation concernée ou dans GitHub.')}
        actions={
          <Select aria-label={tr('Filtrer par état')} value={state} onChange={(e) => setState(e.target.value)} className="w-44">
            <option value="">{tr('Tous les états')}</option>
            {(Object.keys(FEEDBACK_STATE) as PlatformFeedbackRow['status'][]).map((k) => (
              <option key={k} value={k}>
                {FEEDBACK_STATE[k]}
              </option>
            ))}
          </Select>
        }
      />
      {!rows.length && <p className="m-0 px-5 pb-4 text-muted">{tr('Aucun retour dans cet état.')}</p>}
      <ul className="m-0 flex list-none flex-col p-0">
        {rows.slice(0, 50).map((f) => (
          <li key={f.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line px-5 py-2">
            <span className="min-w-0 flex-1 basis-48">
              <span className="block truncate font-medium" title={f.title}>
                {f.title}
              </span>
              <span className={small}>
                {f.tenant} · {f.kind} · {day(f.created_at)}
              </span>
            </span>
            <Badge tone={f.status === 'new' ? 'swell' : f.status === 'done' ? 'calm' : 'neutral'}>{FEEDBACK_STATE[f.status] ?? f.status}</Badge>
            {f.github_issue_url && (
              <a href={f.github_issue_url} target="_blank" rel="noreferrer" className="sl-link">
                {tr('Issue')}
                <NewTabHint />
              </a>
            )}
            {f.status !== 'done' && (
              <Button size="sm" variant="ghost" disabled={mark.isPending} onClick={() => mark.mutate(f)}>
                {tr('Marquer traité')}
              </Button>
            )}
          </li>
        ))}
      </ul>
    </Card>
  )
}

/** Journal des actions de la console (lot SE, point 14) : qui, quoi, quand, quelle organisation. */
export function ConsoleActions() {
  const [action, setAction] = useState('')
  const q = useQuery({ queryKey: ['platform', 'journal', action], queryFn: () => api.platform.journal(action || undefined) })
  const [all, setAll] = useState(false)
  const entries = q.data?.entries ?? []
  const shown = all ? entries : entries.slice(0, 15)
  return (
    <Card>
      <CardHeader
        title={tr('Journal de la console')}
        count={entries.length || undefined}
        subtitle={tr('Ce qui a été fait depuis la console, par qui et sur quelle organisation.')}
        actions={
          <Select aria-label={tr('Filtrer par action')} value={action} onChange={(e) => setAction(e.target.value)} className="w-56">
            <option value="">{tr('Toutes les actions')}</option>
            {(q.data?.actions ?? []).map((a) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
          </Select>
        }
      />
      {!entries.length && <p className="m-0 px-5 pb-4 text-muted">{tr('Aucune action au journal.')}</p>}
      <ul className="m-0 flex list-none flex-col p-0">
        {shown.map((e, i) => (
          <li key={`${e.at}-${i}`} className="flex flex-wrap items-baseline gap-x-3 border-t border-line px-5 py-2">
            <span className="min-w-0 flex-1 basis-48">{e.detail ?? e.action}</span>
            <span className={small}>
              {e.tenant ?? tr('plateforme')} · {e.who ?? '—'} · {ago(e.at)}
            </span>
          </li>
        ))}
      </ul>
      {entries.length > shown.length && (
        <div className="border-t border-line px-5 py-2">
          <Button size="sm" variant="ghost" onClick={() => setAll(true)}>
            {tr('Tout afficher ({length})', { length: entries.length })}
          </Button>
        </div>
      )}
    </Card>
  )
}

/** Activité par organisation (lot SE, point 16) : des agrégats, jamais de contenu. */
export function ConsoleActivity() {
  const q = useQuery({ queryKey: ['platform', 'activity'], queryFn: api.platform.activity })
  const rows = q.data ?? []
  const asleep = rows.filter((r) => r.asleep).length
  return (
    <Card id="console-activite">
      <CardHeader
        title={tr('Activité par organisation')}
        subtitle={asleep ? tr('{asleep} essai{v} sans passage depuis 7 jours.', { asleep, v: asleep > 1 ? 's' : '' }) : tr('Personnes actives, dernier passage, stockage et questions à l’assistant. Des nombres, aucun contenu.')}
      />
      {!rows.length && <p className="m-0 px-5 pb-4 text-muted">{tr('Aucune organisation hébergée.')}</p>}
      {rows.length > 0 && (
        <div role="region" tabIndex={0} aria-label={tr('Activité par organisation, défilant')} className="overflow-x-auto">
          <table className="w-full min-w-[620px] border-collapse">
            <caption className="sr-only">{tr('Activité par organisation')}</caption>
            <thead>
              <tr className="text-left text-[length:var(--sl-text-min)] text-muted">
                <th className="border-t border-line px-5 py-2 font-normal">{tr('Organisation')}</th>
                <th className="border-t border-line px-3 py-2 font-normal">{tr('Actives 7 j / 30 j')}</th>
                <th className="border-t border-line px-3 py-2 font-normal">{tr('Dernier passage')}</th>
                <th className="border-t border-line px-3 py-2 font-normal">{tr('Stockage')}</th>
                <th className="border-t border-line px-5 py-2 font-normal">{tr('Questions (30 j)')}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td className="border-t border-line px-5 py-2">
                    <span className="font-medium">{r.name}</span>{' '}
                    {r.asleep && <Badge tone="swell">{tr('S’endort')}</Badge>}
                    {r.suspended && <Badge tone="rough">{tr('Suspendue')}</Badge>}
                  </td>
                  <td className="border-t border-line px-3 py-2 font-data">
                    {r.active_7} / {r.active_30} <span className="text-muted">{tr('sur {members}', { members: r.members })}</span>
                  </td>
                  <td className="border-t border-line px-3 py-2">{r.last_seen ? ago(r.last_seen) : tr('jamais')}</td>
                  <td className="border-t border-line px-3 py-2 font-data">{tr('{mb} Mo', { mb: Math.round(r.storage_mb) })}</td>
                  <td className="border-t border-line px-5 py-2 font-data">{r.ai_questions_30}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

/** Sessions d'opérateur (lot SE, point 22) : connexions ouvertes à la console, « Révoquer ». */
export function ConsoleSessions() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['platform', 'sessions'], queryFn: api.platform.sessions })
  const revoke = useMutation({
    mutationFn: api.platform.revokeSession,
    onSuccess: (rows) => {
      qc.setQueryData(['platform', 'sessions'], rows)
      toast.success(tr('Session révoquée'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const rows = q.data ?? []
  return (
    <Card>
      <CardHeader title={tr('Connexions à la console')} count={rows.length || undefined} subtitle={tr('Sessions ouvertes des opérateurs et des auditeurs. Un appareil perdu ou une session oubliée se ferme ici.')} />
      <ul className="m-0 flex list-none flex-col p-0">
        {rows.map((s) => (
          <li key={s.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line px-5 py-2">
            <span className="min-w-0 flex-1 basis-48">
              <span className="font-medium">{s.name}</span>{' '}
              {s.role === 'auditeur' && <Badge>{tr('Auditeur')}</Badge>}{' '}
              {s.current && <Badge tone="calm">{tr('Cette session')}</Badge>}
              <span className={`block ${small}`}>
                {[s.browser, s.ip, s.method].filter(Boolean).join(' · ')} · {tr('ouverte {created}, vue {seen}', { created: ago(s.created_at), seen: s.last_seen_at ? ago(s.last_seen_at) : '—' })}
              </span>
            </span>
            {!s.current && (
              <Button
                size="sm"
                variant="ghost"
                disabled={revoke.isPending}
                onClick={async () => {
                  // B-39 : la confirmation nomme la personne et ce qu'elle perd
                  const ok = await askConfirm(
                    tr('Révoquer la session de {name} ?', { name: s.name }),
                    tr('Sur cet appareil ({browser}), {name} devra se reconnecter à la console. Ses droits d’opérateur ne changent pas.',{ name: s.name, browser: s.browser ?? tr('navigateur inconnu') }),
                    tr('Révoquer'),
                  )
                  if (ok) revoke.mutate(s.id)
                }}
              >
                {tr('Révoquer')}
              </Button>
            )}
          </li>
        ))}
      </ul>
    </Card>
  )
}
