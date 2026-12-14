import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type AntivirusServerState } from '../../api'
import { ANTIVIRUS_LABEL, confirmation, nextAction } from '../../lib/antivirus'
import { bytes } from '../../lib/machine'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { askConfirm } from '../../components/ui/confirm'
import { toast } from '../../components/ui/toast'
import { tr, locale } from '../../lib/i18n'

const TONE: Record<AntivirusServerState, 'calm' | 'swell' | 'rough' | 'neutral'> = {
  marche: 'calm',
  arret: 'neutral',
  demarrage: 'swell',
  arret_en_cours: 'swell',
  erreur: 'rough',
  inconnu: 'neutral',
}

const when = (iso: string) => new Date(iso).toLocaleString(locale(), { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

/**
 * Antivirus du serveur (rc.20, #159) : la console écrit une demande, le serveur l'applique
 * (setline-antivirus) et écrit son état. Aucun conteneur n'accède à Docker.
 */
export function ConsoleAntivirus() {
  const qc = useQueryClient()
  const q = useQuery({
    queryKey: ['platform', 'antivirus'],
    queryFn: api.platform.antivirus,
    refetchInterval: (query) => (query.state.data?.pending || query.state.data?.state === 'demarrage' ? 5_000 : 60_000),
  })
  const set = useMutation({
    mutationFn: ({ action, confirm }: { action: 'marche' | 'arret'; confirm: boolean }) => api.platform.setAntivirus(action, confirm),
    onSuccess: (a) => {
      qc.setQueryData(['platform', 'antivirus'], a)
      toast.success(tr('Demande envoyée au serveur : elle s’applique en moins d’une minute (le démarrage prend 1 à 2 minutes).'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const a = q.data
  if (!a || !a.managed) return null
  const action = nextAction(a)
  const busy = set.isPending || a.pending !== null
  const go = async () => {
    const ask = confirmation(a, action)
    if (ask && !(await askConfirm(ask.title, ask.text, action === 'arret' ? tr('Arrêter') : tr('Démarrer')))) return
    set.mutate({ action, confirm: ask !== null })
  }
  return (
    <Card>
      <CardHeader
        title={tr('Antivirus du serveur')}
        subtitle={tr('Analyse des fichiers déposés, pour les organisations qui l’activent dans leurs Réglages. Arrêté, l’option leur est indiquée « non disponible sur ce serveur ».')}
        actions={<Badge tone={TONE[a.state]}>{a.pending ? (a.pending === 'marche' ? tr('Démarrage demandé') : tr('Arrêt demandé')) : ANTIVIRUS_LABEL[a.state]}</Badge>}
      />
      <div className="flex flex-col gap-3 px-5 pb-4">
        <dl className="m-0 grid grid-cols-1 gap-x-6 gap-y-1 sm:grid-cols-2">
          <div className="flex justify-between gap-3">
            <dt className="text-muted">{tr('Mémoire')}</dt>
            <dd className="m-0 text-right">{a.mem_bytes != null ? tr('{bytes} utilisés', { bytes: bytes(a.mem_bytes) }) : tr('environ {bytes} en marche', { bytes: bytes(a.mem_needed) })}</dd>
          </div>
          <div className="flex justify-between gap-3">
            <dt className="text-muted">{tr('Disponible sur la machine')}</dt>
            <dd className={a.low_memory ? 'm-0 text-right text-swell' : 'm-0 text-right'}>{bytes(a.mem_available)}</dd>
          </div>
          <div className="flex justify-between gap-3">
            <dt className="text-muted">{tr('Signatures')}</dt>
            <dd className={a.up_to_date === false ? 'm-0 text-right text-rough' : 'm-0 text-right'}>
              {a.signatures_loaded ? (a.up_to_date === false ? tr('{signatures_loaded}, volume {signatures_volume}', { signatures_loaded: a.signatures_loaded, signatures_volume: a.signatures_volume }) : tr('{signatures_loaded}, à jour', { signatures_loaded: a.signatures_loaded })) : '—'}
            </dd>
          </div>
          <div className="flex justify-between gap-3">
            <dt className="text-muted">{tr('Organisations qui l’utilisent')}</dt>
            <dd className="m-0 text-right">{a.organisations_enabled}</dd>
          </div>
        </dl>
        {a.low_memory && action === 'marche' && (
          <p className="m-0 rounded-ui-sm bg-swell/12 px-3 py-2 text-swell">{tr('Mémoire disponible trop basse pour le démarrer sans risque (environ {bytes}).', { bytes: bytes(a.mem_needed) })}</p>
        )}
        {a.up_to_date === false && <p className="m-0 rounded-ui-sm bg-rough/12 px-3 py-2 text-rough">{tr('Signatures chargées plus anciennes que celles du volume : relancez-le (arrêter, puis démarrer).')}</p>}
        {a.state === 'erreur' && a.message && <p className="m-0 rounded-ui-sm bg-rough/12 px-3 py-2 text-rough">{a.message}</p>}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-muted">{a.date ? tr('État relevé le {when}', { when: when(a.date) }) : tr('État pas encore relevé par le serveur')}</span>
          <Button variant={action === 'arret' ? 'secondary' : 'primary'} disabled={busy} onClick={() => void go()}>
            {action === 'arret' ? tr('Arrêter l’antivirus') : tr('Démarrer l’antivirus')}
          </Button>
        </div>
        {a.history.length > 0 && (
          <details>
            <summary className="cursor-pointer text-muted">{tr('Historique')}</summary>
            <ul className="m-0 mt-1 flex list-none flex-col gap-0.5 p-0">
              {a.history.map((e) => (
                <li key={e.at}>{tr('{when} · {v} demandé par {by}', { when: when(e.at), v: e.action === 'marche' ? tr('démarrage') : tr('arrêt'), by: e.by })}</li>
              ))}
            </ul>
          </details>
        )}
      </div>
    </Card>
  )
}
