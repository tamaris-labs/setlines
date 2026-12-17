import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useRef, useState } from 'react'

import { api, type AgendaItem, type MeetingDetail, type RidaProposal } from '../../api'
import { aiStatusQuery } from '../../components/AssistantPanel'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { askConfirm } from '../../components/ui/confirm'
import { ThreadPanel } from '../../components/ThreadPanel'
import { Card, CardHeader, itemBox } from '../../components/ui/Card'
import { FormShell } from '../../components/ui/FormShell'
import type { Issue } from '../../lib/apiError'
import { EditableText } from '../../components/ui/Editable'
import { Combobox } from '../../components/ui/Combobox'
import { Field, Input, Select, Textarea } from '../../components/ui/Field'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { RichText } from '../../components/ui/RichText'
import { RichTextEditor } from '../../components/ui/RichTextEditor'
import { Segmented } from '../../components/ui/Tabs'
import { toast } from '../../components/ui/toast'
import { CodedName, CodeMark } from '../../components/ui/CodeMark'
import { cn } from '../../lib/cn'
import { download, pagesToPdf, printPalette } from '../../lib/download'
import { fileName } from '../../lib/exports'
import { localDay } from '../../lib/format'
import { frDate, kindLabel, retentionLabel, slideSvg, supportSlides, type Slide, type Tone } from '../../lib/instances'
import { pro, usePptxShown } from '../../lib/extensions'
import type { PageAction } from '../../lib/pageActions'
import { projectPath } from '../../lib/router'
import { meetingActions, type MeetingKey, type ScreenAction } from '../../lib/screenActions'
import { useMe } from '../../lib/session'
import { locale, tr } from '../../lib/i18n'

const toneText: Record<string, string> = { calm: 'text-calm', swell: 'text-swell', rough: 'text-rough', muted: 'text-muted' }
const toneDot: Record<string, string> = { calm: 'bg-calm', swell: 'bg-swell', rough: 'bg-rough', muted: 'bg-line-strong' }

/** Une séance : on la prépare (support en direct), on la tient (support figé, RIDA), on valide. */
export function MeetingPage({ id }: { id: string }) {
  const qc = useQueryClient()
  const me = useMe().data
  const pptx = usePptxShown(me)
  const query = useQuery({ queryKey: ['meeting', id], queryFn: () => api.meetings.get(id), retry: false })
  const [tab, setTab] = useState<'support' | 'seance' | 'cr'>('support')
  const [closing, setClosing] = useState(false)
  const m = query.data

  const apply = (next: MeetingDetail) => {
    qc.setQueryData(['meeting', id], next)
    qc.invalidateQueries({ queryKey: ['meetings', next.project_id] })
    qc.invalidateQueries({ queryKey: ['actions'] })
    qc.invalidateQueries({ queryKey: ['decisions', next.project_id] })
  }
  const run = useMutation({
    mutationFn: (fn: () => Promise<MeetingDetail>) => fn(),
    onSuccess: apply,
    onError: (e: Error) => toast.error(e.message),
  })

  // Une séance tenue s'ouvre sur la saisie du RIDA ; une séance validée, sur son compte rendu
  useEffect(() => {
    if (m?.status === 'held') setTab('seance')
    if (m?.status === 'closed') setTab('cr')
  }, [m?.id, m?.status])

  const slides = useMemo(
    () =>
      m
        ? supportSlides(m.support, {
            title: m.title,
            project: m.project,
            scheduledAt: m.scheduled_at,
            location: m.location,
            frozenAt: m.frozen_at,
          })
        : [],
    [m],
  )

  // Chargement, introuvable, refus, panne : l'enveloppe commune (0.7.2)
  if (!m)
    return (
      <QueryState query={query} shape="block" fallback={tr('La séance ne s’est pas chargée.')}>
        {() => null}
      </QueryState>
    )

  const exportSupport = async (format: 'pdf' | 'pptx') => {
    try {
      await api.recordExport(format === 'pdf' ? 'support-pdf' : 'support-pptx', m.project_id)
      const palette = printPalette()
      const name = fileName(kindLabel[m.kind], m.project, localDay(m.scheduled_at))
      if (format === 'pdf') {
        const pages = slides.map((s, i) => slideSvg(s, palette, i + 1, slides.length, `${m.title} · ${frDate(m.scheduled_at)}`))
        download(await pagesToPdf(pages, m.title), `${name}.pdf`)
      } else if (pro.slidesToPptx) download(await pro.slidesToPptx(slides, palette, `${m.title} · ${frDate(m.scheduled_at)}`), `${name}.pptx`)
      toast.success(format === 'pdf' ? tr('PDF prêt') : tr('PowerPoint prêt'))
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  const plan = meetingActions({ status: m.status, canEdit: m.can_edit, isMember: Boolean(me?.is_member), pptx })
  const gesture: Record<MeetingKey, Pick<PageAction, 'onSelect' | 'download'>> = {
    freeze: { onSelect: () => run.mutate(() => api.meetings.freeze(id)) },
    close: { onSelect: () => setClosing(true) },
    ics: { download: `/api/meetings/${m.id}/ics` },
    pdf: { onSelect: () => void exportSupport('pdf') },
    pptx: { onSelect: () => void exportSupport('pptx') },
  }
  const toAction = (a: ScreenAction<MeetingKey>): PageAction => ({ label: a.label, group: a.group, ...gesture[a.key] })

  const steps = [
    ['planned', tr('Préparer')],
    ['held', tr('Tenir')],
    ['closed', tr('Compte rendu validé')],
  ] as const
  const stepIndex = steps.findIndex(([s]) => s === m.status)

  return (
    <div className="flex flex-col gap-5">
      {/* Écran de détail (0.7.2, option A) : « Projet › séance » dans la barre ; le parent d'une
          séance est son projet (onglet Instances), que la route ne dit pas */}
      <ScreenHeader
        title={m.title}
        titleNode={<CodedName code={m.code} lines={2} name={m.can_edit ? <EditableText label={tr('Titre de la séance')} value={m.title} onSave={(title) => title.trim().length >= 2 && run.mutate(() => api.meetings.patch(id, { title }))} /> : m.title} />}
        parent={{ href: `${projectPath(m.project_id)}?onglet=instances`, label: m.project }}
        step={plan.primary}
        primary={plan.primary ? toAction(plan.primary) : undefined}
        secondary={plan.menu.map(toAction)}
      >
        <p className="m-0 flex flex-wrap items-center gap-2">
          <Badge tone="accent">{kindLabel[m.kind]}</Badge>
          <span className="text-muted">
            {tr('{day} à {time}', { day: frDate(m.scheduled_at), time: new Date(m.scheduled_at).toLocaleTimeString(locale(), { hour: '2-digit', minute: '2-digit' }) })}
            {m.location ? ` · ${m.location}` : ''}
          </span>
        </p>
      </ScreenHeader>

      <ol className="m-0 flex list-none flex-wrap items-center gap-2 p-0" aria-label={tr('Étapes de la séance')}>
        {steps.map(([s, label], i) => (
          <li key={s} className="flex items-center gap-2">
            {i > 0 && <span aria-hidden="true" className="h-px w-6 bg-line-strong" />}
            <span
              aria-current={i === stepIndex ? 'step' : undefined}
              className={cn(
                'rounded-full px-3 py-1 text-[length:var(--sl-text-small)]',
                i < stepIndex && 'bg-calm/12 text-calm',
                i === stepIndex && 'bg-accent text-accent-ink font-semibold',
                i > stepIndex && 'bg-sunken text-muted',
              )}
            >
              {i + 1}. {label}
            </span>
          </li>
        ))}
        <li className="text-[length:var(--sl-text-small)] text-muted">
          {m.status === 'planned'
            ? tr('Le support suit le projet en direct.')
            : m.status === 'held'
              ? tr('Support figé le {frDate} : saisissez informations, décisions et actions.', { frDate: frDate(m.frozen_at) })
              : tr('Validé le {frDate} par {closed_by} : la séance ne change plus.', { frDate: frDate(m.closed_at), closed_by: m.closed_by })}
        </li>
      </ol>

      <Segmented
        label={tr('Vue de la séance')}
        value={tab}
        options={[
          ['support', tr('Support')],
          ['seance', tr('Séance et RIDA')],
          ['cr', tr('Compte rendu')],
        ]}
        onChange={setTab}
      />

      {tab === 'support' && <SupportView slides={slides} />}
      {tab === 'seance' && <SessionView m={m} run={(fn) => run.mutate(fn)} onChange={apply} />}
      {tab === 'cr' && <ReportView m={m} run={(fn) => run.mutate(fn)} />}

      <MyNotes m={m} onRida={(text) => run.mutate(() => api.meetings.note(m.id, text))} />

      {closing && <CloseDialog m={m} onClose={() => setClosing(false)} onDone={apply} />}
    </div>
  )
}

function SupportView({ slides }: { slides: Slide[] }) {
  return (
    <ol className="m-0 grid list-none gap-4 p-0 lg:grid-cols-2">
      {slides.map((s, i) => (
        <li key={`${s.title}-${i}`}>
          <Card className="flex aspect-[16/9] min-w-0 flex-col gap-3 overflow-hidden border-l-4 border-l-accent p-5">
            <div className="flex items-baseline justify-between gap-2">
              <h2 className="m-0 text-[length:var(--sl-card-title)] font-display-style">{s.title}</h2>
              <span className="font-data text-[length:var(--sl-text-min)] text-muted">
                {i + 1} / {slides.length}
              </span>
            </div>
            {s.lead && (
              <div className="grid grid-cols-3 gap-2">
                {s.lead.map((l) => (
                  <div key={l.label} className="rounded-ui-sm bg-sunken p-2.5">
                    <div className="text-[length:var(--sl-text-min)] text-muted">{l.label}</div>
                    <div className={cn('font-data text-[length:var(--sl-card-title)] font-semibold', l.tone && toneText[l.tone])}>{l.value}</div>
                  </div>
                ))}
              </div>
            )}
            {!s.lines.length && s.empty && <p className="m-0 text-muted">{s.empty}</p>}
            <ul className="m-0 flex min-h-0 list-none flex-col gap-1.5 overflow-y-auto p-0">
              {s.lines.map((l, j) => (
                <li key={j} className="flex items-baseline gap-2">
                  <span className={cn('mt-1.5 h-2 w-2 shrink-0 rounded-full', toneDot[(l.tone as Exclude<Tone, undefined>) ?? ''] ?? 'bg-ink')} />
                  <span className={cn('min-w-0 flex-1', l.tone === 'muted' && 'text-muted')}>{l.text}</span>
                  {l.aside && <span className={cn('shrink-0 text-[length:var(--sl-text-small)]', l.tone ? toneText[l.tone] : 'text-muted')}>{l.aside}</span>}
                </li>
              ))}
            </ul>
          </Card>
        </li>
      ))}
    </ol>
  )
}

type Run = (fn: () => Promise<MeetingDetail>) => void

function SessionView({ m, run, onChange }: { m: MeetingDetail; run: Run; onChange: (m: MeetingDetail) => void }) {
  const open = m.can_edit
  return (
    <div className="grid min-w-0 gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] [&>*]:min-w-0">
      <div className="flex flex-col gap-5">
        <Agenda m={m} run={run} />
        <Participants m={m} run={run} />
        {(open || m.recordings.length > 0) && <RecordingPanel m={m} onChange={onChange} run={run} />}
        <Card>
          <CardHeader title={tr('Fil de la séance')} subtitle={tr('Questions avant la séance, documents projetés, compléments après : tout reste ici.')} />
          <ThreadPanel kind="meeting" id={m.id} projectId={m.project_id} />
        </Card>
      </div>
      <Rida m={m} run={run} />
    </div>
  )
}

function Agenda({ m, run }: { m: MeetingDetail; run: Run }) {
  const [text, setText] = useState('')
  const save = (agenda: AgendaItem[]) => run(() => api.meetings.patch(m.id, { agenda }))
  return (
    <Card>
      <CardHeader title={tr('Ordre du jour')} subtitle={m.status === 'planned' ? tr('Pré-rempli depuis le projet : ajustez-le.') : undefined} />
      <ol className="m-0 flex list-none flex-col p-0">
        {m.agenda.map((a, i) => (
          <li key={`${a.title}-${i}`} className="flex items-center gap-2 border-b border-line px-5 py-2 last:border-0">
            <span className="font-data text-muted">{i + 1}.</span>
            <span className="flex-1">{a.title}</span>
            {a.kind === 'decision' && <Badge tone="swell">{tr('Décision attendue')}</Badge>}
            {m.can_edit && (
              <button type="button" aria-label={tr('Retirer {title}', { title: a.title })} className="text-muted hover:text-ink" onClick={() => save(m.agenda.filter((_, j) => j !== i))}>
                ×
              </button>
            )}
          </li>
        ))}
      </ol>
      {m.can_edit && (
        <form
          className="flex flex-wrap gap-2 border-t border-line px-5 py-3"
          onSubmit={(e) => {
            e.preventDefault()
            if (!text.trim()) return
            save([...m.agenda, { title: text.trim(), kind: 'point' }])
            setText('')
          }}
        >
          <Input aria-label={tr('Nouveau point')} placeholder={tr('Ajouter un point…')} value={text} onChange={(e) => setText(e.target.value)} className="min-w-0 flex-1" />
          <Button size="sm" type="submit" variant="secondary" disabled={!text.trim()}>{tr('Point')}</Button>
          <Button
            size="sm"
            type="button"
            variant="secondary"
            disabled={!text.trim()}
            onClick={() => {
              save([...m.agenda, { title: text.trim(), kind: 'decision' }])
              setText('')
            }}
          >{tr('Décision attendue')}</Button>
        </form>
      )}
    </Card>
  )
}

function Participants({ m, run }: { m: MeetingDetail; run: Run }) {
  // Affichage immédiat de l'accord, en attendant la réponse du serveur
  const [local, setLocal] = useState<Record<string, boolean>>({})
  useEffect(() => setLocal({}), [m.participants])
  return (
    <Card>
      <CardHeader title={tr('Participants')} subtitle={m.can_edit ? tr('Présence et accord pour l’enregistrement, saisis en séance.') : undefined} />
      <ul className="m-0 flex list-none flex-col p-0">
        {m.participants.map((p) => (
          <li key={p.id} className="flex flex-wrap items-center gap-3 border-b border-line px-5 py-2 last:border-0">
            <span className={cn('flex-1', p.present === false && 'text-muted line-through')}>
              {p.name}
              {!p.user_id && <span className="ml-1.5 text-[length:var(--sl-text-min)] text-muted">{tr('(extérieur)')}</span>}
            </span>
            {m.can_edit ? (
              <>
                <Segmented
                  label={tr('Présence de {name}', { name: p.name })}
                  value={p.present === null ? 'unknown' : p.present ? 'yes' : 'no'}
                  options={[
                    ['yes', tr('Présent')],
                    ['no', tr('Absent')],
                  ]}
                  onChange={(v) => run(() => api.meetings.mark(m.id, p.id, { present: v === 'yes' }))}
                />
                <label className="flex items-center gap-1.5 text-[length:var(--sl-text-small)]">
                  <input
                    type="checkbox"
                    checked={local[p.id] ?? Boolean(p.consent_at)}
                    onChange={(e) => {
                      const consent = e.target.checked
                      setLocal((l) => ({ ...l, [p.id]: consent }))
                      run(() => api.meetings.mark(m.id, p.id, { consent }))
                    }}
                  />{tr('Accord enregistrement')}</label>
              </>
            ) : (
              <span className="text-[length:var(--sl-text-small)] text-muted">{p.present === false ? tr('Absent') : p.present ? tr('Présent') : ''}</span>
            )}
          </li>
        ))}
      </ul>
    </Card>
  )
}

function RecordingPanel({ m, onChange, run }: { m: MeetingDetail; onChange: (m: MeetingDetail) => void; run: Run }) {
  const [recorder, setRecorder] = useState<MediaRecorder | null>(null)
  const [seconds, setSeconds] = useState(0)
  const [busy, setBusy] = useState(false)
  const chunks = useRef<Blob[]>([])
  const missing = m.participants.filter((p) => p.present !== false && !p.consent_at).map((p) => p.name)

  useEffect(() => {
    if (!recorder) return
    const timer = window.setInterval(() => setSeconds((s) => s + 1), 1000)
    return () => window.clearInterval(timer)
  }, [recorder])

  const send = async (blob: Blob, name: string) => {
    setBusy(true)
    try {
      onChange(await api.meetings.record(m.id, blob, name))
      toast.success(tr('Enregistrement déposé'))
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const start = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const rec = new MediaRecorder(stream)
      chunks.current = []
      rec.ondataavailable = (e) => e.data.size && chunks.current.push(e.data)
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop())
        const type = rec.mimeType.split(';')[0] || 'audio/webm'
        void send(new Blob(chunks.current, { type }), tr('seance-{slice}.{v}', { slice: m.scheduled_at.slice(0, 10), v: type.includes('ogg') ? 'ogg' : type.includes('mp4') ? 'm4a' : 'webm' }))
      }
      rec.start(1000)
      setSeconds(0)
      setRecorder(rec)
    } catch {
      toast.error(tr('Le micro n\'est pas accessible : autorisez-le dans le navigateur, ou déposez un fichier.'))
    }
  }
  const stop = () => {
    recorder?.stop()
    setRecorder(null)
  }

  return (
    <Card>
      <CardHeader title={tr('Enregistrement')} subtitle={tr('L’audio sert de mémoire de la séance. Le RIDA peut être proposé par l’assistant à partir de vos notes ; la transcription automatique n’est pas encore disponible.')} />
      <div className="flex flex-col gap-3 px-5 py-4">
        {m.can_record && (
          <>
            {missing.length > 0 ? (
              <p className="m-0 rounded-ui-sm bg-swell/12 px-3 py-2 text-[length:var(--sl-text-small)] text-swell">{tr('Pas d\'enregistrement sans l\'accord de chacun : il manque {join}. Cochez « Accord enregistrement » ou marquez la personne absente.', { join: missing.join(', ') })}</p>
            ) : (
              <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Tous les participants présents ont donné leur accord ; il est tracé au journal.')}</p>
            )}
            <div className="flex flex-wrap items-center gap-2">
              {recorder ? (
                <Button variant="secondary" onClick={stop}>{tr('■ Arrêter et déposer · {floor}:{padStart}', { floor: Math.floor(seconds / 60), padStart: String(seconds % 60).padStart(2, '0') })}</Button>
              ) : (
                <Button variant="secondary" disabled={missing.length > 0 || busy} onClick={() => void start()}>{tr('● Enregistrer')}</Button>
              )}
              <label className={cn('cursor-pointer rounded-ui-sm px-3 py-1.5 text-accent hover:underline', (missing.length > 0 || busy) && 'pointer-events-none opacity-50')}>{tr('Déposer un fichier audio')}<input
                  type="file"
                  accept="audio/*,.webm,.m4a,.mp3,.wav,.ogg"
                  className="sr-only"
                  disabled={missing.length > 0 || busy}
                  onChange={(e) => {
                    const f = e.target.files?.[0]
                    if (f) void send(f, f.name)
                    e.target.value = ''
                  }}
                />
              </label>
            </div>
            <label className="flex flex-wrap items-center gap-2 text-[length:var(--sl-text-small)]">
              <span className="text-muted">{tr('Conservation de l\'audio')}</span>
              <span className="w-[min(320px,100%)]">
                <Select value={m.audio_retention} onChange={(e) => run(() => api.meetings.patch(m.id, { audio_retention: e.target.value as MeetingDetail['audio_retention'] }))}>
                  {Object.entries(retentionLabel).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </Select>
              </span>
            </label>
          </>
        )}
        {m.recordings.map((r) => (
          <div key={r.id} className="flex flex-col gap-1.5 rounded-ui-sm border border-line p-3">
            <span className="flex flex-wrap items-center justify-between gap-2 text-[length:var(--sl-text-small)]">
              <span>{tr('{filename} · {round} ko · {created_by}', { filename: r.filename, round: Math.round(r.size / 1024), created_by: r.created_by })}</span>
              {m.can_record && !r.deleted && (
                <button type="button" className="text-rough hover:underline" onClick={async () => (await askConfirm(tr('Supprimer l’audio « {filename} » ?', { filename: r.filename }), tr('L’enregistrement est effacé ; le relevé de la séance reste. C’est définitif.'))) && run(() => api.meetings.removeRecording(r.id))}>{tr('Supprimer l\'audio')}</button>
              )}
            </span>
            {r.deleted ? <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Audio supprimé (durée de conservation atteinte ou suppression).')}</span> : <audio controls preload="none" src={api.meetings.audioUrl(r.id)} className="w-full" />}
            <span className="text-[length:var(--sl-text-min)] text-muted">{tr('Accord de : {v}', { v: r.consents.join(', ') || '—' })}</span>
          </div>
        ))}
      </div>
    </Card>
  )
}

function Rida({ m, run }: { m: MeetingDetail; run: Run }) {
  const [kind, setKind] = useState<'info' | 'decision' | 'action'>('decision')
  const [text, setText] = useState('')
  const [owner, setOwner] = useState('')
  const [due, setDue] = useState('')
  const people = m.participants.filter((p) => p.user_id)
  const submit = () => {
    const t = text.trim()
    if (t.length < 1) return
    if (kind === 'info') run(() => api.meetings.note(m.id, t))
    else if (kind === 'decision') run(() => api.meetings.decide(m.id, t))
    else {
      const p = people.find((x) => x.user_id === owner)
      run(() => api.meetings.act(m.id, { text: t, owner_id: p?.user_id ?? null, owner_name: p ? null : owner || null, due_date: due || null }))
    }
    setText('')
    setDue('')
  }
  const total = m.notes.length + m.decisions_list.length + m.actions_list.length
  return (
    <Card>
      <CardHeader title={tr('RIDA')} subtitle={tr('Relevé d\'informations, de décisions et d\'actions, saisi en séance.')} />
      {m.can_edit && (
        <form
          className="flex flex-col gap-2 border-b border-line px-5 py-3"
          onSubmit={(e) => {
            e.preventDefault()
            submit()
          }}
        >
          <Segmented
            label={tr('Type d\'élément')}
            value={kind}
            options={[
              ['info', tr('Information')],
              ['decision', tr('Décision')],
              ['action', tr('Action')],
            ]}
            onChange={setKind}
          />
          <Textarea
            aria-label={tr('Texte')}
            rows={2}
            placeholder={kind === 'info' ? tr('Ce qui a été dit…') : kind === 'decision' ? tr('Ce qui est décidé…') : tr('Ce qui doit être fait…')}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
                e.preventDefault()
                submit()
              }
            }}
          />
          {kind === 'action' && (
            <div className="flex flex-wrap gap-2">
              <span className="w-[min(240px,100%)]">
                <Combobox aria-label={tr('Porteur')} placeholder={tr('Porteur…')} value={owner} onChange={setOwner} options={people.map((p) => ({ id: p.user_id as string, label: p.name }))} recentKey="person" />
              </span>
              <Input aria-label={tr('Échéance')} type="date" value={due} onChange={(e) => setDue(e.target.value)} className="w-44" />
            </div>
          )}
          <div className="flex items-center justify-between gap-2">
            <span className="text-[length:var(--sl-text-min)] text-muted">{tr('Ctrl + Entrée pour ajouter')}</span>
            <Button size="sm" type="submit" disabled={!text.trim()}>{tr('Ajouter')}</Button>
          </div>
        </form>
      )}
      {m.can_edit && m.status !== 'closed' && <RidaAssist m={m} run={run} />}
      {total === 0 && <p className="m-0 px-5 py-4 text-muted">{tr('Rien de relevé pour l\'instant.')}</p>}
      <RidaList title={tr('Informations')} items={m.notes.map((n) => ({ id: n.id, text: n.text }))} onRemove={m.can_edit ? async (nid) => (await askConfirm(tr('Retirer cette information ?'), m.notes.find((n) => n.id === nid)?.text ?? '', tr('Retirer'))) && run(() => api.meetings.removeNote(m.id, nid)) : undefined} />
      <RidaList title={tr('Décisions')} items={m.decisions_list.map((d) => ({ id: d.id, code: d.code, text: d.text, aside: d.replaced ? tr('remplacée') : undefined }))} tone="accent" />
      <RidaList
        title={tr('Actions')}
        items={m.actions_list.map((a) => ({
          id: a.id,
          code: a.code,
          text: a.text,
          aside: `${a.owner ?? tr('sans porteur')}${a.due_date ? ` · ${frDate(a.due_date, false)}` : ''}${a.done ? tr(' · faite') : ''}`,
        }))}
      />
    </Card>
  )
}

function RidaList({
  title,
  items,
  onRemove,
  tone,
}: {
  title: string
  items: { id: string; code?: string | null; text: string; aside?: string }[]
  onRemove?: (id: string) => void
  tone?: 'accent'
}) {
  if (!items.length) return null
  return (
    <section className="border-b border-line px-5 py-3 last:border-0">
      <h3 className="m-0 mb-1.5 text-[length:var(--sl-text-min)] font-semibold tracking-wide text-muted uppercase">{title}</h3>
      <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
        {items.map((i) => (
          <li key={i.id} className="flex items-baseline gap-2">
            <span className={cn('mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full', tone === 'accent' ? 'bg-accent' : 'bg-ink')} />
            <span className="flex-1"><CodeMark code={i.code} fixed className="mr-1.5" />{i.text}</span>
            {i.aside && <span className="shrink-0 text-[length:var(--sl-text-small)] text-muted">{i.aside}</span>}
            {onRemove && (
              <button type="button" aria-label={tr('Retirer')} className="text-muted hover:text-ink" onClick={() => onRemove(i.id)}>
                ×
              </button>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}

/** Brouillon du compte rendu à partir du RIDA : rien à ressaisir, tout à relire. */
function draftReport(m: MeetingDetail): string {
  const lines = [tr('{title} — séance du {frDate}', { title: m.title, frDate: frDate(m.scheduled_at) })]
  const present = m.participants.filter((p) => p.present !== false).map((p) => p.name)
  const absent = m.participants.filter((p) => p.present === false).map((p) => p.name)
  if (present.length) lines.push(tr('Présents : {join}', { join: present.join(', ') }))
  if (absent.length) lines.push(tr('Excusés : {join}', { join: absent.join(', ') }))
  if (m.notes.length) lines.push('', tr('Informations'), ...m.notes.map((n) => `- ${n.text}`))
  if (m.decisions_list.length) lines.push('', tr('Décisions'), ...m.decisions_list.map((d) => `- ${d.code ? `${d.code} ` : ''}${d.text}`))
  if (m.actions_list.length)
    lines.push('', tr('Actions'), ...m.actions_list.map((a) => `- ${a.code ? `${a.code} ` : ''}${a.text} (${a.owner ?? tr('sans porteur')}${a.due_date ? tr(', pour le {frDate}', { frDate: frDate(a.due_date) }) : ''})`))
  return lines.join('\n')
}

function ReportView({ m, run }: { m: MeetingDetail; run: Run }) {
  const [text, setText] = useState(m.summary ?? '')
  if (m.status === 'closed')
    return (
      <Card className="flex flex-col gap-3 p-5">
        <RichText text={m.summary ?? ''} />
        <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Validé et diffusé le {frDate} par {closed_by}. Les décisions sont au registre du projet ; les actions se suivent dans la fiche projet et le tableau de bord de chaque porteur.', { frDate: frDate(m.closed_at), closed_by: m.closed_by })}</p>
      </Card>
    )
  return (
    <Card className="flex flex-col gap-3 p-5">
      <p className="m-0 text-muted">{tr('Le compte rendu se prépare à partir du RIDA. Relisez-le, complétez-le, puis validez : il est alors diffusé aux participants et plus rien ne change.')}</p>
      {m.can_edit ? (
        <>
          <RichTextEditor aria-label={tr('Compte rendu')} rows={14} value={text} onChange={setText} images={{ kind: 'meeting', id: m.id }} placeholder={tr('Compte rendu…')} />
          <div className="flex flex-wrap justify-end gap-2">
            <Button variant="ghost" onClick={() => setText(draftReport(m))}>{tr('Repartir du RIDA')}</Button>
            <Button variant="secondary" disabled={text === (m.summary ?? '')} onClick={() => run(() => api.meetings.patch(m.id, { summary: text }))}>{tr('Enregistrer le brouillon')}</Button>
          </div>
        </>
      ) : (
        m.summary ? <RichText text={m.summary} /> : <p className="m-0">{tr('Pas encore de compte rendu.')}</p>
      )}
    </Card>
  )
}

function CloseDialog({ m, onClose, onDone }: { m: MeetingDetail; onClose: () => void; onDone: (m: MeetingDetail) => void }) {
  const [text, setText] = useState(m.summary || draftReport(m))
  const close = async () => {
    const next = await api.meetings.close(m.id, text.trim())
    onDone(next)
    toast.success(tr('Compte rendu validé et diffusé aux participants'))
  }
  const check = (): Issue[] => (text.trim().length < 3 ? [{ field: 'summary', text: tr('Le compte rendu est à rédiger (3 caractères au moins)') }] : [])
  const audio = m.recordings.some((r) => !r.deleted) && m.audio_retention === 'validation'
  return (
    <FormShell
      variant="center"
      onClose={onClose}
      title={tr('Valider le compte rendu')}
      description={tr('Après validation, la séance, ses décisions et son RIDA ne changent plus ; les participants sont prévenus.')}
      validate={check}
      onSubmit={close}
      submitLabel={tr('Valider et diffuser')}
    >
      <Field name="summary" label={tr('Compte rendu')} required>
        {(id, hint, invalid) => <Textarea id={id} aria-describedby={hint} aria-invalid={invalid} rows={14} value={text} onChange={(e) => setText(e.target.value)} />}
      </Field>
      {m.status === 'planned' && <p className="m-0 text-[length:var(--sl-text-small)] text-swell">{tr('Le support sera figé à cet instant.')}</p>}
      {audio && <p className="m-0 text-[length:var(--sl-text-small)] text-swell">{tr("L'audio de la séance sera supprimé (conservation : jusqu'à la validation).")}</p>}
    </FormShell>
  )
}

/** Notes en vrac → RIDA proposé par l'assistant ; chaque élément s'ajoute d'un clic, ou pas. */
function RidaAssist({ m, run }: { m: MeetingDetail; run: Run }) {
  const ai = useQuery(aiStatusQuery)
  const [open, setOpen] = useState(false)
  const [notes, setNotes] = useState('')
  const [proposal, setProposal] = useState<RidaProposal | null>(null)
  const [added, setAdded] = useState<Set<string>>(new Set())
  const propose = useMutation({
    mutationFn: () => api.ai.rida(m.id, notes.trim() || undefined),
    onSuccess: (p) => {
      setProposal(p)
      setAdded(new Set())
      if (!p.decisions.length && !p.actions.length && !p.informations.length) toast.error(tr('Rien à proposer à partir de ces notes'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (!ai.data?.enabled) return null
  const add = (key: string, fn: () => Promise<MeetingDetail>) => {
    run(fn)
    setAdded((s) => new Set(s).add(key))
  }
  const ownerOf = (name: string | null) => m.participants.find((p) => p.user_id && name && p.name.toLowerCase() === name.toLowerCase())

  if (!open)
    return (
      <div className="border-b border-line px-5 py-2.5">
        <Button size="sm" variant="ghost" onClick={() => setOpen(true)}>{tr('Proposer le RIDA à partir de notes')}</Button>
      </div>
    )
  return (
    <div className="flex flex-col gap-2 border-b border-line bg-bg px-5 py-3">
      <Textarea
        aria-label={tr('Notes de séance')}
        rows={4}
        placeholder={tr('Collez vos notes en vrac. Vide : les informations déjà relevées servent de notes.')}
        value={notes}
        onChange={(e) => setNotes(e.target.value)}
      />
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="secondary" disabled={propose.isPending} onClick={() => propose.mutate()}>
          {propose.isPending ? tr('Lecture des notes…') : tr('Proposer')}
        </Button>
        <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>{tr('Fermer')}</Button>
      </div>
      {proposal && (
        <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
          {proposal.decisions.map((d) => (
            <Proposed key={`d:${d}`} label={tr('Décision')} text={d} done={added.has(`d:${d}`)} onAdd={() => add(`d:${d}`, () => api.meetings.decide(m.id, d))} />
          ))}
          {proposal.actions.map((a) => {
            const owner = ownerOf(a.owner_name)
            const key = `a:${a.text}`
            return (
              <Proposed
                key={key}
                label={tr('Action')}
                text={a.text}
                aside={`${a.owner_name ?? tr('sans porteur')}${a.due_date ? ` · ${frDate(a.due_date, false)}` : ''}`}
                done={added.has(key)}
                onAdd={() =>
                  add(key, () => api.meetings.act(m.id, { text: a.text, owner_id: owner?.user_id ?? null, owner_name: owner ? null : a.owner_name, due_date: a.due_date }))
                }
              />
            )
          })}
          {proposal.informations.map((i) => (
            <Proposed key={`i:${i}`} label={tr('Information')} text={i} done={added.has(`i:${i}`)} onAdd={() => add(`i:${i}`, () => api.meetings.note(m.id, i))} />
          ))}
        </ul>
      )}
    </div>
  )
}

function Proposed({ label, text, aside, done, onAdd }: { label: string; text: string; aside?: string; done: boolean; onAdd: () => void }) {
  return (
    <li className={`flex flex-wrap items-center gap-2 ${itemBox} px-3 py-2`}>
      <Badge tone="accent">{label}</Badge>
      <span className="min-w-0 flex-1">{text}</span>
      {aside && <span className="text-[length:var(--sl-text-small)] text-muted">{aside}</span>}
      <Button size="sm" variant={done ? 'ghost' : 'secondary'} disabled={done} onClick={onAdd}>
        {done ? tr('Ajouté') : tr('Ajouter')}
      </Button>
    </li>
  )
}

/**
 * Mes notes (rc.12, lot EG) : un bloc-notes à soi pour préparer la séance puis noter pendant,
 * que l'on soit invité ou pilote. Personne d'autre ne le lit ; il est enregistré en quittant le
 * champ. Qui tient la séance peut verser une ligne (ou la sélection) dans le RIDA partagé.
 */
function MyNotes({ m, onRida }: { m: MeetingDetail; onRida: (text: string) => void }) {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['meeting-notes', m.id], queryFn: () => api.meetings.myNotes(m.id) })
  const [draft, setDraft] = useState<string | null>(null)
  const area = useRef<HTMLTextAreaElement>(null)
  const save = useMutation({
    mutationFn: (text: string) => api.meetings.saveMyNotes(m.id, text),
    onSuccess: (n) => {
      qc.setQueryData(['meeting-notes', m.id], n)
      setDraft(null)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const text = draft ?? query.data?.text ?? ''
  const dirty = draft !== null && draft !== (query.data?.text ?? '')
  const canPour = m.can_edit && m.status !== 'closed'
  const pour = () => {
    const el = area.current
    if (!el) return
    const { selectionStart: a, selectionEnd: b, value } = el
    let picked = value.slice(a, b).trim()
    if (!picked) {
      // Sans sélection : la ligne du curseur
      const start = value.lastIndexOf('\n', a - 1) + 1
      const end = value.indexOf('\n', a)
      picked = value.slice(start, end === -1 ? undefined : end).trim()
    }
    if (picked) onRida(picked.replace(/^[-•*]\s*/, ''))
    else toast.error(tr('Placez le curseur sur une ligne, ou sélectionnez un passage'))
  }
  return (
    <Card>
      <CardHeader
        title={tr('Mes notes')}
        subtitle={tr('Visibles de vous seul : préparez vos questions, notez pendant la séance. Elles n’entrent pas dans le compte rendu.')}
        mobileSubtitle
        actions={
          canPour ? (
            <Button size="sm" variant="secondary" onClick={pour}>{tr('Verser la ligne dans le RIDA')}</Button>
          ) : undefined
        }
      />
      <div className="flex flex-col gap-2 p-4">
        <textarea
          ref={area}
          aria-label={tr('Mes notes de séance')}
          className="min-h-40 w-full rounded-ui-sm border border-line-strong bg-surface p-3 text-ink"
          placeholder={tr('Points à soulever, questions, ce que je veux obtenir…')}
          value={text}
          disabled={query.isPending}
          onChange={(e) => setDraft(e.target.value)}
          onBlur={() => dirty && save.mutate(text)}
        />
        <p className="m-0 text-[length:var(--sl-text-min)] text-muted" aria-live="polite">
          {save.isPending ? tr('Enregistrement…') : dirty ? tr('Modifié : enregistré en quittant le champ') : query.data?.updated_at ? tr('Enregistré le {frDate}', { frDate: frDate(query.data.updated_at) }) : tr('Rien de noté pour l’instant')}
        </p>
      </div>
    </Card>
  )
}
