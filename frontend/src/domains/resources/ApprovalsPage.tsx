import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Approval } from '../../api'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/EmptyState'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { askConfirm, askReason } from '../../components/ui/confirm'
import { toast } from '../../components/ui/toast'
import { day } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { daysLabel } from '../../lib/timesheet'
import { CodeMark } from '../../components/ui/CodeMark'
import { coded } from '../../lib/codes'

/**
 * Temps à valider (0.4.3) : les semaines envoyées sur les projets à temps validés que l'on
 * conduit. Une liste, au téléphone comme à l'ordinateur : « Valider », ou « Renvoyer » avec un
 * motif dit à la personne. Le serveur ne montre que les projets que l'on peut modifier.
 */
export function ApprovalsPage() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['time', 'approvals'], queryFn: api.time.approvals })
  const decide = useMutation({
    mutationFn: (v: { id: string; person: string; decision: 'approve' | 'return'; reason?: string }) => api.time.decide(v.id, v.decision, v.reason),
    onSuccess: (out, v) => {
      qc.setQueryData(['time', 'approvals'], out)
      // Le retour nomme la personne prévenue (0.7.2)
      toast.success(v.decision === 'approve' ? tr('Semaine de {person} validée', { person: v.person }) : tr('Semaine renvoyée à {person}', { person: v.person }))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const giveBack = async (a: Approval) => {
    const reason = await askReason(tr('Renvoyer la semaine de {person} ?', { person: a.person }), tr('Dites ce qui est à revoir : la personne le lit avec la semaine renvoyée.'), tr('Renvoyer'))
    if (reason) decide.mutate({ id: a.id, person: a.person, decision: 'return', reason })
  }
  const approve = async (a: Approval) => {
    const ok = await askConfirm(tr('Valider la semaine de {person} ?', { person: a.person }), tr('Validée, la semaine ne change plus.'), tr('Valider'))
    if (ok) decide.mutate({ id: a.id, person: a.person, decision: 'approve' })
  }
  const items = q.data?.items ?? []
  const missing = q.data?.missing ?? []
  return (
    <div className="flex flex-col gap-6">
      <ScreenHeader title={tr('Temps à valider')} />
      {/* Semaine passée non envoyée (0.6.1) : les noms ne se lisent qu'ici, jamais au Panorama ni par courriel */}
      {missing.length > 0 && (
        <Card>
          <CardHeader title={tr('Semaines non envoyées')} help={tr('La semaine passée, sur les projets à temps validés que vous conduisez. Un résumé du lundi prévient chaque personne, puis vous le dit une semaine plus tard si rien n’a changé.')} />
          <ul className="m-0 list-none p-0">
            {missing.map((m) => (
              <li key={m.project_id} className="border-t border-line px-5 py-3 max-lg:px-4">
                <p className="m-0 font-semibold">
                  {m.people.length > 1 ? tr('{n} personnes n’ont pas envoyé la semaine du {week}', { n: m.people.length, week: day(m.week, false) }) : tr('1 personne n’a pas envoyé la semaine du {week}', { week: day(m.week, false) })}
                </p>
                <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('{project} : {people}', { project: coded({ code: m.project_code, name: m.project }), people: m.people.join(', ') })}</p>
              </li>
            ))}
          </ul>
        </Card>
      )}
      <Card>
        <CardHeader
          title={tr('Semaines envoyées')}
          subtitle={items.length ? tr('{n} semaine{s} à valider', { n: items.length, s: items.length > 1 ? 's' : '' }) : undefined}
          help={tr('Seuls les projets à temps validés envoient leurs semaines. Une semaine validée ne change plus ; renvoyée, elle redevient modifiable.')}
        />
        <QueryState
          query={q}
          shape="list"
          fallback={tr('Les semaines envoyées ne se sont pas chargées.')}
          isEmpty={() => items.length === 0}
          empty={<EmptyState size="block" className="border-t border-line px-5 max-lg:px-4">{tr('Aucune semaine à valider.')}</EmptyState>}
        >
          {() => (
          <ul className="m-0 list-none p-0">
            {items.map((a) => (
              <li key={a.id} className="flex flex-wrap items-start justify-between gap-3 border-t border-line px-5 py-3 max-lg:px-4">
                <div className="min-w-0">
                  <p className="m-0 font-semibold">{a.person}</p>
                  {a.own && <p className="m-0 text-[length:var(--sl-text-small)] text-swell">{tr('Votre propre semaine : la valider est permis, et signalé au journal du projet.')}</p>}
                  <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
                    {tr('{project} · semaine du {week} · {days}', { project: coded({ code: a.project_code, name: a.project }), week: day(a.week, false), days: daysLabel(a.days) })}
                  </p>
                  <ul className="m-0 mt-1 list-none p-0 text-[length:var(--sl-text-small)]">
                    {a.lines.map((l) => (
                      <li key={l.task}>
                        <CodeMark code={l.task_code} />{l.task} · <span className="font-data">{daysLabel(Object.values(l.cells).reduce((s, h) => s + h, 0) / 2)}</span>
                      </li>
                    ))}
                  </ul>
                </div>
                <span className="flex shrink-0 gap-2">
                  <Button size="sm" disabled={decide.isPending} onClick={() => void approve(a)}>
                    {tr('Valider')}
                  </Button>
                  <Button size="sm" variant="ghost" disabled={decide.isPending} onClick={() => void giveBack(a)}>
                    {tr('Renvoyer')}
                  </Button>
                </span>
              </li>
            ))}
          </ul>
          )}
        </QueryState>
      </Card>
    </div>
  )
}
