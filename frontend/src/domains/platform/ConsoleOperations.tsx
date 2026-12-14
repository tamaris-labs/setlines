import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type OperationAction, type PlatformOperations } from '../../api'
import { bytes } from '../../lib/machine'
import { aligned, busy, lineTone, OPERATION_LABEL, progress } from '../../lib/operations'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { askConfirm } from '../../components/ui/confirm'
import { toast } from '../../components/ui/toast'
import { tr, locale } from '../../lib/i18n'

const KEY = ['platform', 'operations']
const when = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString(locale(), { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—'

function useOperations() {
  return useQuery({
    queryKey: KEY,
    queryFn: api.platform.operations,
    refetchInterval: (q) => (busy(q.state.data) ? 3_000 : 60_000),
  })
}

function useOperate() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ action, confirm }: { action: OperationAction; confirm: boolean }) => api.platform.operate(action, confirm),
    onSuccess: (o: PlatformOperations) => {
      qc.setQueryData(KEY, o)
      toast.success(tr('Demande envoyée au serveur'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
}

/**
 * Exploitation depuis la console (rc.21.1, lot SD, décision D4) : sauvegarder l'essai et remettre
 * la démonstration à zéro. La console dépose une demande, un service du serveur l'applique.
 */
export function ConsoleOperations() {
  const q = useOperations()
  const run = useOperate()
  const o = q.data
  if (!o?.managed) return null
  const waiting = busy(o) !== null || run.isPending
  const save = o.results.sauvegarde
  const reset = o.results['remise-demo']
  const resetDemo = async () => {
    const ok = await askConfirm(
      tr('Remettre la démonstration à zéro ?'),
      tr('Tout ce qui a été fait dans la démonstration depuis la nuit est effacé, pour tous les visiteurs, et le jeu d’exemple est recréé. Les visites du jour sont relevées avant. L’essai n’est pas touché.'),
      tr('Remettre à zéro'),
    )
    if (ok) run.mutate({ action: 'remise-demo', confirm: true })
  }
  const msg = progress(o)
  return (
    <Card>
      <CardHeader title={tr('Exploitation')} subtitle={tr('Une demande à la fois : la console la dépose, le serveur l’applique et écrit le résultat ici.')} />
      <div className="flex flex-col gap-3 px-5 pb-4">
        {msg && (
          <p role="status" className={o.stuck ? 'm-0 text-swell' : 'm-0 text-muted'}>
            {msg}
          </p>
        )}
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <Button size="sm" variant="primary" disabled={waiting} onClick={() => run.mutate({ action: 'sauvegarde', confirm: false })}>
            {tr('Sauvegarder maintenant')}
          </Button>
          <span className="min-w-0 flex-1 text-[length:var(--sl-text-small)] text-muted">
            {save
              ? save.ok
                ? tr('Dernière : {name} · {size} · {when}', { name: save.details?.name ?? '—', size: bytes(save.details?.size_bytes ?? null), when: when(save.date) })
                : tr('Dernière demande en échec ({when}) : {message}', { when: when(save.date), message: save.message })
              : tr('Aucune sauvegarde demandée depuis la console.')}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <Button size="sm" variant="secondary" disabled={waiting} onClick={() => void resetDemo()}>
            {tr('Remettre la démo à zéro')}
          </Button>
          <span className="min-w-0 flex-1 text-[length:var(--sl-text-small)] text-muted">
            {reset ? (reset.ok ? tr('Dernière : {when} · {message}', { when: when(reset.date), message: reset.message }) : tr('Dernière demande en échec ({when}) : {message}', { when: when(reset.date), message: reset.message })) : tr('Chaque nuit à 4 h, et ici à la demande.')}
          </span>
        </div>
        {o.history.length > 0 && (
          <details>
            <summary className="cursor-pointer text-muted">{tr('Dernières demandes ({length})', { length: o.history.length })}</summary>
            <ul className="m-0 mt-2 flex list-none flex-col gap-1 p-0">
              {o.history.map((h, i) => (
                <li key={`${h.date}-${i}`} className="flex flex-wrap items-baseline gap-x-2 text-[length:var(--sl-text-small)]">
                  <Badge tone={h.ok ? 'calm' : 'rough'}>{h.ok ? tr('Fait') : tr('Échec')}</Badge>
                  <span>{OPERATION_LABEL[h.action as OperationAction] ?? h.action}</span>
                  <span className="text-muted">
                    {when(h.date)}
                    {h.by ? ` · ${h.by}` : ''}
                  </span>
                </li>
              ))}
            </ul>
          </details>
        )}
      </div>
    </Card>
  )
}

/**
 * Contrôle de la plateforme (rc.21.1, point 21) : versions, builds et schéma des deux instances,
 * antivirus voulu et réel, dernier relevé de la machine et résumé de verifier.sh, relancé à la
 * demande.
 */
export function ConsoleControl() {
  const q = useOperations()
  const run = useOperate()
  const o = q.data
  if (!o?.managed) return null
  const c = o.control
  const same = aligned(c.instances)
  return (
    <Card id="console-controle">
      <CardHeader
        title={tr('Contrôle de la plateforme')}
        subtitle={c.verification_date ? tr('Vérification du {when}, chaque heure et à la demande.', { when: when(c.verification_date) }) : tr('Aucune vérification relevée pour l’instant.')}
        actions={
          <Button size="sm" disabled={busy(o) !== null || run.isPending} onClick={() => run.mutate({ action: 'controle', confirm: false })}>
            {tr('Relancer')}
          </Button>
        }
      />
      <div className="flex flex-col gap-3 px-5 pb-4">
        {c.instances.length > 0 && (
          <div role="region" tabIndex={0} aria-label={tr('Instances, défilant')} className="overflow-x-auto">
            <table className="w-full min-w-[420px] border-collapse text-[length:var(--sl-text-small)]">
              <caption className="sr-only">{tr('Instances')}</caption>
              <thead>
                <tr className="text-left text-muted">
                  <th className="py-1 pr-3 font-normal">{tr('Instance')}</th>
                  <th className="py-1 pr-3 font-normal">{tr('Version')}</th>
                  <th className="py-1 pr-3 font-normal">{tr('Build')}</th>
                  <th className="py-1 font-normal">{tr('Schéma')}</th>
                </tr>
              </thead>
              <tbody>
                {c.instances.map((i) => (
                  <tr key={i.name} className="border-t border-line">
                    <td className="py-1 pr-3 font-medium">{i.name}</td>
                    <td className="py-1 pr-3 font-data">{i.version ?? '—'}</td>
                    <td className="py-1 pr-3 font-data">{i.build ?? '—'}</td>
                    <td className="py-1 font-data">{i.schema ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!same && <p className="m-0 mt-1 text-swell">{tr('Les deux instances ne servent pas la même version, le même build ou le même schéma.')}</p>}
          </div>
        )}
        <dl className="m-0 grid grid-cols-1 gap-x-6 gap-y-1 sm:grid-cols-2">
          <div className="flex justify-between gap-3">
            <dt className="text-muted">{tr('Antivirus voulu / réel')}</dt>
            <dd className={c.antivirus_wanted && c.antivirus_state && c.antivirus_wanted !== c.antivirus_state ? 'm-0 text-right text-swell' : 'm-0 text-right'}>
              {c.antivirus_wanted ?? '—'} / {c.antivirus_state ?? '—'}
            </dd>
          </div>
          <div className="flex justify-between gap-3">
            <dt className="text-muted">{tr('Dernier relevé de la machine')}</dt>
            <dd className="m-0 text-right">{when(c.machine_date)}</dd>
          </div>
        </dl>
        {c.verification.length > 0 && (
          <details open={c.problems.length > 0}>
            <summary className="cursor-pointer">
              {c.problems.length ? tr('{length} problème{v} à voir', { length: c.problems.length, v: c.problems.length > 1 ? 's' : '' }) : tr('Tout va bien ({length} contrôles)', { length: c.verification.length })}
            </summary>
            <ul className="m-0 mt-2 flex list-none flex-col gap-0.5 p-0 font-data text-[length:var(--sl-text-min)]">
              {c.verification.map((line, i) => (
                <li key={i} className={lineTone(line) === 'rough' ? 'text-rough' : lineTone(line) === 'calm' ? '' : 'text-muted'}>
                  {line}
                </li>
              ))}
            </ul>
          </details>
        )}
      </div>
    </Card>
  )
}
