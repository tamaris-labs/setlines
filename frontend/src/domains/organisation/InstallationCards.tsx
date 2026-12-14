import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api } from '../../api'
import { dateTime } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader, cardBox } from '../../components/ui/Card'
import { toast } from '../../components/ui/toast'

const phraseKey = ['backup-phrase']

/** Phrase des sauvegardes (0.2.3, S5) : état sans la phrase ; en production, rappel tant que
 * l'administrateur n'a pas confirmé l'avoir rangée. */
const phraseQuery = { queryKey: phraseKey, queryFn: api.security.backupPhrase }

export function BackupPhraseReminder() {
  const q = useQuery({ ...phraseQuery, retry: false })
  if (!q.data?.reminder) return null
  return (
    <div role="alert" className="rounded-ui border border-swell/40 bg-swell/10 px-4 py-3">
      <strong>{tr('Rangez la phrase des sauvegardes.')}</strong>{' '}
      <span className="text-muted">{tr('Sans elle, les sauvegardes d’une machine perdue sont illisibles. Affichez-la dans Sécurité et confirmez qu’elle est au coffre.')}</span>
    </div>
  )
}

export function BackupPhraseCard() {
  const qc = useQueryClient()
  const q = useQuery({ ...phraseQuery, retry: false })
  const [phrase, setPhrase] = useState<string | null>(null)
  const show = useMutation({
    mutationFn: api.security.showBackupPhrase,
    onSuccess: (r) => setPhrase(r.phrase),
    onError: (e: Error) => toast.error(e.message),
  })
  const confirm = useMutation({
    mutationFn: api.security.confirmBackupPhrase,
    onSuccess: (s) => {
      qc.setQueryData(phraseKey, s)
      toast.success(tr('Phrase des sauvegardes confirmée rangée'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const s = q.data
  if (!s?.applicable) return null
  return (
    <Card>
      <CardHeader
        title={tr('Phrase des sauvegardes')}
        subtitle={tr('Elle chiffre les sauvegardes. Perdez la machine sans elle, et elles sont illisibles : rangez-la dans un coffre, à part de la machine.')}
      />
      <div className="flex flex-col gap-3 px-5 pb-4">
        {phrase === null ? (
          <div>
            <Button size="sm" variant="secondary" disabled={show.isPending} onClick={() => show.mutate()}>{tr('Afficher la phrase')}</Button>
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <code className="select-all break-all rounded-ui border border-line bg-sunken px-3 py-2">{phrase}</code>
            <Button size="sm" variant="ghost" onClick={() => setPhrase(null)}>{tr('Masquer')}</Button>
          </div>
        )}
        {s.confirmed_at ? (
          <span className="text-muted">{tr('Confirmée rangée le {dateTime}.', { dateTime: dateTime(s.confirmed_at) })}</span>
        ) : (
          <div className="flex flex-wrap items-center gap-3">
            <Button size="sm" disabled={confirm.isPending} onClick={() => confirm.mutate()}>{tr('J’ai rangé la phrase')}</Button>
            <span className="text-muted">{tr('Pour une installation d’essai, ce n’est pas obligatoire ; en production, le rappel reste affiché.')}</span>
          </div>
        )}
      </div>
    </Card>
  )
}

/** Messagerie du serveur (0.2.3, A6-A7) : réglage lu, courriel d'essai à son adresse. */
export function MailTestCard() {
  const q = useQuery({ queryKey: ['mail-state'], queryFn: api.security.mail })
  const [result, setResult] = useState<{ ok: boolean; message: string } | null>(null)
  const test = useMutation({
    mutationFn: api.security.mailTest,
    onSuccess: setResult,
    onError: (e: Error) => setResult({ ok: false, message: e.message }),
  })
  const m = q.data
  if (!m) return null
  return (
    <Card>
      <CardHeader
        title={tr('Courriel du serveur')}
        subtitle={tr('Les liens de connexion partent par ce serveur de messagerie. Envoyez-vous un courriel d’essai avant d’en avoir besoin.')}
        actions={<Button size="sm" variant="secondary" disabled={test.isPending} onClick={() => test.mutate()}>{tr('Envoyer un courriel d’essai')}</Button>}
      />
      <div className="flex flex-col gap-2 px-5 pb-4">
        <span className="text-muted">
          {m.configured
            ? tr('Serveur {host}:{port}, connexion {security}, expéditeur {sender}.', { host: m.host ?? '', port: m.port ?? '', security: m.security ?? '', sender: m.sender ?? '' })
            : tr('Aucun serveur de messagerie réglé : les liens de connexion sont écrits au journal du serveur, pas envoyés (SETLINE_SMTP_HOST).')}
        </span>
        {result && (
          <div role={result.ok ? 'status' : 'alert'} className={result.ok ? `${cardBox} px-4 py-3` : 'rounded-ui border border-rough/40 bg-rough/10 px-4 py-3'}>
            {result.message}
          </div>
        )}
      </div>
    </Card>
  )
}
