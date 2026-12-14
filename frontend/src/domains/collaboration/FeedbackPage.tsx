import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, ApiError, type Feedback, type FeedbackKind, type FeedbackStatus } from '../../api'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { Select } from '../../components/ui/Field'
import { Segmented } from '../../components/ui/Tabs'
import { toast } from '../../components/ui/toast'
import { editorMail } from '../../lib/feedback'
import { dateTime, localToday } from '../../lib/format'
import { EmptyState } from '../../components/ui/EmptyState'
import { FeedbackDialog } from '../../components/FeedbackDialog'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { tr } from '../../lib/i18n'
import { NewTabHint } from '../../components/ui/NewTabHint'

const kindLabel: Record<FeedbackKind, string> = { bug: tr('Anomalie'), idea: tr('Idée'), question: tr('Question') }
const kindTone = { bug: 'rough', idea: 'accent', question: 'neutral' } as const
const statusLabel: Record<FeedbackStatus, string> = {
  new: tr('Nouveau'),
  triaged: tr('Qualifié'),
  sent: tr('Envoyé sur GitHub'),
  done: tr('Traité'),
  rejected: tr('Écarté'),
}
const filters = [
  ['open', tr('À traiter')],
  ['all', tr('Tous')],
] as const

async function copy(text: string, what: string) {
  try {
    await navigator.clipboard.writeText(text)
    toast.success(tr('{what} copié en Markdown', { what }))
  } catch {
    toast.error(tr('Copie impossible : le navigateur l’a refusée'))
  }
}

function download(text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/markdown' }))
  const a = document.createElement('a')
  a.href = url
  a.download = tr('retours-setlines-{localToday}.md', { localToday: localToday() })
  a.click()
  URL.revokeObjectURL(url)
}

function AdminGate() {
  return (
    <Card className="max-w-md p-5">
      <p className="m-0">{tr('Le traitement des retours est réservé à l\'administrateur de l\'organisation. Vous pouvez toujours en envoyer avec le bouton « Envoyer un retour ».')}</p>
    </Card>
  )
}

function FeedbackItem({ item, githubEnabled, editor }: { item: Feedback; githubEnabled: boolean; editor?: { email: string; version: string } }) {
  const queryClient = useQueryClient()
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['feedback'] })
  const setStatus = useMutation({
    mutationFn: (status: FeedbackStatus) => api.feedback.setStatus(item.id, status),
    onSuccess: refresh,
  })
  const toGithub = useMutation({
    mutationFn: () => api.feedback.toGithub(item.id),
    onSuccess: (f) => {
      toast.success(tr('Issue créée sur GitHub'), {
        action: { label: tr('Ouvrir'), onClick: () => window.open(f.github_issue_url ?? '', '_blank') },
      })
      refresh()
    },
    onError: (e: Error) => toast.error(e.message),
  })

  return (
    <article className="flex flex-col gap-3 border-t border-line px-5 py-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={kindTone[item.kind]}>{kindLabel[item.kind]}</Badge>
        <h3 className="m-0 text-[length:var(--sl-text)] font-semibold">{item.title}</h3>
        <span className="ml-auto text-[length:var(--sl-text-small)] text-muted">
          {dateTime(item.created_at)}
          {item.author ? ` · ${item.author}` : ''} · {item.page ?? tr('page inconnue')}
        </span>
      </div>
      <p className="m-0 whitespace-pre-line text-ink">{item.message}</p>
      <div className="flex flex-wrap items-center gap-2">
        <Select
          aria-label={tr('Statut du retour')}
          value={item.status}
          onChange={(e) => setStatus.mutate(e.target.value as FeedbackStatus)}
          className="w-auto"
        >
          {Object.entries(statusLabel).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
        <Button size="sm" onClick={async () => copy(await api.feedback.markdown(item.id), tr('Retour'))}>{githubEnabled ? tr('Copier en Markdown') : tr('Copier')}</Button>
        {editor && (
          <Button size="sm" variant="ghost" onClick={async () => window.location.assign(editorMail(editor.email, editor.version, item.title, await api.feedback.markdown(item.id)))}>{tr('Transmettre à l’éditeur')}</Button>
        )}
        {item.github_issue_url ? (
          <a href={item.github_issue_url} target="_blank" rel="noreferrer" className="sl-link">{tr('Voir l\'issue GitHub')}<NewTabHint /></a>
        ) : (
          githubEnabled && (
            <Button size="sm" variant="ghost" disabled={toGithub.isPending} onClick={() => toGithub.mutate()}>
              {toGithub.isPending ? tr('Création…') : tr('Créer l’issue GitHub')}
            </Button>
          )
        )}
      </div>
    </article>
  )
}

export function FeedbackPage() {
  const [filter, setFilter] = useState<'open' | 'all'>('open')
  const [sending, setSending] = useState(false)
  const config = useQuery({ queryKey: ['feedback', 'config'], queryFn: api.feedback.config })
  const list = useQuery({ queryKey: ['feedback', 'list'], queryFn: api.feedback.list, retry: false })
  const unauthorized = list.error instanceof ApiError && list.error.status === 403

  const items = (list.data ?? []).filter((f) => filter === 'all' || f.status === 'new' || f.status === 'triaged')

  return (
    <div className="flex flex-col gap-6">
      <ScreenHeader
        title={tr('Retours')}
        note={
          config.data?.github_enabled
            ? tr('Les retours envoyés depuis l\'application. Copiez-les en Markdown pour les transmettre à l\'équipe de développement, ou créez une demande dans GitHub.')
            : tr('Les retours envoyés depuis l’application : suivez-les ici, copiez-les ou transmettez-les à l’éditeur.')
        }
      />

      {unauthorized ? (
        <AdminGate />
      ) : (
        <Card className="overflow-hidden">
          <CardHeader
            title={`${items.length} retour${items.length > 1 ? 's' : ''}`}
            subtitle={
              config.data?.github_enabled
                ? tr('Création d\'issues activée sur {github_repo}', { github_repo: config.data.github_repo })
                : tr('Les retours restent dans l’application.')
            }
            actions={
              <>
                <Segmented label={tr('Filtre')} value={filter} options={filters} onChange={setFilter} />
                {/* Liste vide : rien à copier ni à télécharger (0.3.0, lot 1) */}
                {items.length > 0 && (
                  <>
                  <Button size="sm" variant="primary" onClick={async () => copy(await api.feedback.exportOpen(), tr('Lot de retours'))}>{tr('Copier tous les retours à traiter')}</Button>
                  <Button size="sm" onClick={async () => download(await api.feedback.exportOpen())}>{config.data?.github_enabled ? tr('Télécharger en .md') : tr('Télécharger')}</Button>
                  </>
                )}
              </>
            }
          />
          <QueryState
            query={list}
            shape="list"
            fallback={tr('Les retours ne se sont pas chargés.')}
            isEmpty={() => items.length === 0}
            empty={
              <EmptyState size="block" className="border-t border-line px-5" action={<Button onClick={() => setSending(true)}>{tr('Envoyer un retour')}</Button>}>{tr('Aucun retour à traiter.')}</EmptyState>
            }
          >
            {() =>
              items.map((item) => (
                <FeedbackItem key={item.id} item={item} githubEnabled={!!config.data?.github_enabled} editor={config.data?.editor_email ? { email: config.data.editor_email, version: config.data.version } : undefined} />
              ))
            }
          </QueryState>
        </Card>
      )}
      <FeedbackDialog open={sending} onOpenChange={setSending} />
    </div>
  )
}
