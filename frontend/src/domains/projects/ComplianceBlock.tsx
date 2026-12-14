import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useId, useState } from 'react'

import { api, type ComplianceChecklist, type CompliancePoint, type ComplianceState, type Project, type ProjectCompliance } from '../../api'
import { CompliancePill } from '../../components/CompliancePill'
import { COMPLIANCE_ANCHOR, COMPLIANCE_OPEN_EVENT } from '../../components/LaunchDialog'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Input, Select } from '../../components/ui/Field'
import { Segmented } from '../../components/ui/Tabs'
import { toast } from '../../components/ui/toast'
import { cn } from '../../lib/cn'
import { day } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { DocumentLink } from '../../components/DocumentLink'

/** Titre d'une check-list, sans le mot « porte » (relecture ergonome 0.5.3) */
const BEFORE = { launch: tr('à passer avant le lancement'), closeout: tr('à passer avant la clôture') } as const
const STATES: readonly (readonly [ComplianceState, string])[] = [
  ['todo', tr('À faire')],
  ['done', tr('Fait')],
  ['not_applicable', tr('Sans objet')],
]

/** Porte que le projet doit passer ensuite (`NEXT_GATE` du serveur) : seule elle peut bloquer */
const NEXT_GATE: Partial<Record<Project['status'], ComplianceChecklist['gate']>> = { draft: 'launch', active: 'closeout', suspended: 'closeout' }


const complianceQuery = (projectId: string) => ({ queryKey: ['compliance', projectId], queryFn: () => api.compliance.project(projectId) })

/**
 * Conformité d'un projet (0.5.3, L12, vue 4) : les check-lists actives qui s'appliquent, point
 * par point. Coché par le responsable du projet ou un référent conformité ; « sans objet » demande
 * une phrase ; la pièce est un document du projet, lu avec ses propres droits. Sans check-list
 * active (ou module coupé), rien ne s'affiche. Replié par défaut (#496) : le titre et l'état
 * suffisent à la synthèse, le détail s'ouvre à la demande. Rouge réservé au blocage (0.7.4) :
 * une check-list bloquante ne l'est qu'à la porte que le projet doit passer ensuite.
 */
export function ComplianceBlock({ projectId, status }: { projectId: string; status?: Project['status'] }) {
  const query = useQuery({ ...complianceQuery(projectId), retry: false })
  const [open, setOpen] = useState(false)
  const bodyId = useId()
  useEffect(() => {
    const show = () => setOpen(true)
    window.addEventListener(COMPLIANCE_OPEN_EVENT, show)
    return () => window.removeEventListener(COMPLIANCE_OPEN_EVENT, show)
  }, [])
  const c = query.data
  if (!c?.enabled || c.checklists.length === 0) return null
  return (
    // Même gabarit que les plis voisins de la synthèse (« Historique », QuestionGroup) : filet,
    // titre de groupe, chevron (panel « après » 0.7.4) ; l'état reste lisible pli fermé.
    <section id={COMPLIANCE_ANCHOR} aria-label={tr('Conformité')} className="sl-group flex scroll-mt-20 flex-col gap-3">
      {/* Titre seul dans le h2 (relecture 0.7.4) : la pastille d'état se lit à côté, pas dans le plan des titres */}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h2 className="m-0">
          <button
            type="button"
            aria-expanded={open}
            aria-controls={bodyId}
            onClick={() => setOpen((v) => !v)}
            className="sl-group-title flex min-h-[var(--sl-target-min)] flex-wrap items-center gap-2 bg-transparent p-0 text-left text-[length:var(--sl-text-min)] font-semibold tracking-wide text-muted uppercase hover:text-ink"
          >
            <span aria-hidden="true" className={cn('inline-block transition-transform', open ? 'rotate-90' : '')}>›</span>
            {tr('Conformité')}
          </button>
        </h2>
        <span className="font-sans text-[length:var(--sl-text-small)]">
          {c.missing_required > 0 ? (
            <CompliancePill health={c.health}>{c.missing_required === 1 ? tr('1 obligatoire manquant') : tr('{n} obligatoires manquants', { n: c.missing_required })}</CompliancePill>
          ) : (
            <CompliancePill health="ok">{tr('à jour')}</CompliancePill>
          )}
        </span>
      </div>
      <Card id={bodyId} hidden={!open}>
        {open && c.checklists.map((list) => <Checklist key={list.template_id ?? list.name} projectId={projectId} list={list} c={c} nextGate={status ? NEXT_GATE[status] : undefined} />)}
        {open && c.can_check && <p className="m-0 border-t border-line px-5 py-2 text-[length:var(--sl-text-min)] text-muted">{tr('Coché par le responsable du projet ou un référent conformité. « Sans objet » demande une phrase. La pièce est un document du projet, lu avec ses propres droits.')}</p>}
      </Card>
    </section>
  )
}

function Checklist({ projectId, list, c, nextGate }: { projectId: string; list: ComplianceChecklist; c: ProjectCompliance; nextGate?: ComplianceChecklist['gate'] }) {
  // Sans statut connu, on s'en tient à l'état d'ensemble calculé par le serveur
  const blocking = list.mode === 'block' && list.missing_required > 0 && (nextGate !== undefined ? list.gate === nextGate : c.health === 'blocked')
  return (
    <section aria-label={list.name}>
      <h3 className="m-0 border-y border-line bg-sunken px-5 py-2 text-[length:var(--sl-text-small)] font-semibold">
        {list.name}{list.gate ? ` · ${BEFORE[list.gate]}` : ''} · {list.summary}
        {blocking && <span className="ml-2 font-semibold text-danger">
            <span aria-hidden="true">■&nbsp;</span>
            {tr('bloque le passage')}
          </span>}
      </h3>
      <ul className="m-0 list-none p-0">
        {list.points.map((point) => (
          <PointRow key={point.item_id ?? point.label} projectId={projectId} point={point} c={c} />
        ))}
      </ul>
    </section>
  )
}

function PointRow({ projectId, point, c }: { projectId: string; point: CompliancePoint; c: ProjectCompliance }) {
  const qc = useQueryClient()
  const [asking, setAsking] = useState(false)
  const [reason, setReason] = useState(point.reason ?? '')
  const [error, setError] = useState<string | null>(null)
  const save = useMutation({
    mutationFn: (body: { state: ComplianceState; reason?: string | null; attachment_id?: string | null }) => api.compliance.check(projectId, point.item_id!, { attachment_id: point.document?.id ?? null, ...body }),
    onSuccess: (x) => {
      qc.setQueryData(['compliance', projectId], x)
      setAsking(false)
      setError(null)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const choose = (state: ComplianceState) => {
    if (state === 'not_applicable') return setAsking(true)
    save.mutate({ state })
  }
  const sub: string[] = []
  if (point.required) sub.push(tr('Obligatoire'))
  if (point.needs_document) sub.push(tr('pièce attendue'))
  const editable = c.can_check && point.item_id
  return (
    <li className="flex flex-wrap items-start gap-x-3 gap-y-1 border-b border-line px-5 py-2.5 last:border-0">
      <div className="flex min-w-0 flex-[1_1_14rem] flex-col">
        <span className="font-medium">{point.label}</span>
        {point.help && point.state === 'todo' && <small className="text-[length:var(--sl-text-small)] text-muted">{point.help}</small>}
        <small className="text-[length:var(--sl-text-small)] text-muted">
          {point.state === 'todo'
            ? sub.join(' · ')
            : point.state === 'done'
              ? tr('Fait par {author} le {day}', { author: point.author ?? '—', day: day(point.updated_at, false) })
              : tr('Sans objet, par {author} le {day} : {reason}', { author: point.author ?? '—', day: day(point.updated_at, false), reason: point.reason ?? '' })}
          {point.document && (
            <>
              {' · '}
              <DocumentLink url={point.document.url} filename={point.document.filename}>{tr('pièce : {name}', { name: point.document.filename })}</DocumentLink>
            </>
          )}
        </small>
        {editable && (point.needs_document || point.document) && c.documents.length > 0 && (
          <Select
            aria-label={tr('Pièce rattachée à « {label} »', { label: point.label })}
            className="mt-1 max-w-[20rem]"
            value={point.document?.id ?? ''}
            onChange={(e) => save.mutate({ state: point.state, reason: point.reason, attachment_id: e.target.value || null })}
          >
            <option value="">{tr('Rattacher un document du projet')}</option>
            {c.documents.map((d) => (
              <option key={d.id} value={d.id}>{d.filename}</option>
            ))}
          </Select>
        )}
      </div>
      {editable ? (
        <Segmented label={tr('État de « {label} »', { label: point.label })} value={asking ? 'not_applicable' : point.state} options={STATES} onChange={choose} />
      ) : (
        <span className="rounded-ui-sm bg-sunken px-2 text-[length:var(--sl-text-min)]">{STATES.find(([v]) => v === point.state)?.[1]}</span>
      )}
      {asking && (
        <form
          className="flex w-full flex-col gap-1.5"
          onSubmit={(e) => {
            e.preventDefault()
            if (reason.trim().length < 3) return setError(tr('Dites en une phrase pourquoi ce point ne s’applique pas.'))
            save.mutate({ state: 'not_applicable', reason: reason.trim() })
          }}
        >
          <label className="text-[length:var(--sl-text-small)] font-semibold" htmlFor={`raison-${point.item_id}`}>{tr('Pourquoi sans objet ?')}</label>
          <Input id={`raison-${point.item_id}`} autoFocus value={reason} maxLength={500} aria-invalid={Boolean(error)} aria-describedby={error ? `raison-err-${point.item_id}` : undefined} placeholder={tr('Dites en une phrase pourquoi ce point ne s’applique pas.')} onChange={(e) => setReason(e.target.value)} />
          {error && <p id={`raison-err-${point.item_id}`} className="m-0 text-[length:var(--sl-text-small)] text-danger">{error}</p>}
          <span className="flex gap-2">
            <Button size="sm" type="submit" variant="primary" disabled={save.isPending}>{tr('Enregistrer le motif')}</Button>
            <Button size="sm" type="button" variant="ghost" onClick={() => setAsking(false)}>{tr('Annuler')}</Button>
          </span>
        </form>
      )}
    </li>
  )
}
