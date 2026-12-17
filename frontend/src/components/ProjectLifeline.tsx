import { useEffect, useRef, useState } from 'react'

import { coded } from '../lib/codes'
import { day } from '../lib/format'
import { tr } from '../lib/i18n'
import { lifeline, type LifeEvent, type LifeMark } from '../lib/lifeline'
import { CodeMark } from './ui/CodeMark'

const ROW = 36
const TRACK = 10
/** Écart (part de la largeur) sous lequel deux repères voisins se touchent */
const NEAR = 0.012

export interface LifelineProps {
  start: string | null | undefined
  end: string | null | undefined
  today: string
  progress: number
  forecastEnd?: string | null
  slipDays?: number | null
  events: LifeEvent[]
}

/**
 * Frise de vie d'un projet (revue du design, 0.1.18, synthèse C) : ce qui est fait en trait plein,
 * aujourd'hui, les décisions et arbitrages au-dessus, les jalons dessous, la fin projetée en
 * pointillé. Le dessin est doublé d'une liste pour les lecteurs d'écran. Rien sans dates.
 */
export function ProjectLifeline(props: LifelineProps) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(900)
  useEffect(() => {
    const el = box.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const measure = () => setWidth(Math.max(240, Math.round(el.getBoundingClientRect().width)))
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  const life = lifeline({ ...props, width })
  if (!life) return null
  const rows = (kind: LifeMark['kind']) => Math.max(1, ...life.marks.filter((m) => m.kind === kind && m.row !== null).map((m) => (m.row as number) + 1))
  const up = rows('decision')
  const down = rows('milestone')
  const trackTop = up * ROW + 8
  const slip = props.slipDays ?? 0
  return (
    <div className="flex flex-col gap-3">
      <div ref={box} aria-hidden="true" className="sl-life" style={{ height: trackTop + TRACK + down * ROW + 30 }}>
        <div className="sl-life-track" style={{ top: trackTop }} />
        <div className="sl-life-done" style={{ top: trackTop, width: `${life.done * 100}%` }} />
        {life.forecast !== null && <div className="sl-life-slip" style={{ top: trackTop, left: `${life.end * 100}%`, width: `${(life.forecast - life.end) * 100}%` }} />}
        {life.today !== null && (
          <div className="sl-life-today" style={{ left: `${life.today * 100}%`, top: trackTop - 14, height: TRACK + 28 + (down - 1) * ROW + 26 }}>
            <span>{tr('aujourd’hui')}</span>
          </div>
        )}
        {life.marks.map((m, i) => {
          const tip = `${m.title ?? coded({ code: m.code, name: m.label })} · ${day(m.date)}`
          // Deux repères à un ou deux jours d'écart se recouvraient (audit visuel, A2) : ils s'écartent de quelques pixels
          const near = (o?: { at: number }) => o !== undefined && Math.abs(o.at - m.at) < NEAR
          const nudge = near(life.marks[i + 1]) ? -7 : near(life.marks[i - 1]) ? 7 : 0
          const style = { left: `${m.at * 100}%`, top: trackTop - 3, translate: nudge ? `${nudge}px 0` : undefined }
          return m.href ? (
            <a key={m.key} href={m.href} title={tip} tabIndex={-1} className="sl-life-pt" data-kind={m.kind} data-tone={m.tone} style={style} />
          ) : (
            <span key={m.key} title={tip} className="sl-life-pt" data-kind={m.kind} data-tone={m.tone} style={style} />
          )
        })}
        {life.marks.map((m) => {
          if (m.row === null) return null
          const top = m.kind === 'decision' ? trackTop - 8 - (m.row + 1) * ROW + 2 : trackTop + TRACK + 10 + m.row * ROW
          const side = m.align === 'start' ? { left: 0 } : m.align === 'end' ? { right: 0 } : { left: `${m.at * 100}%`, translate: '-50% 0' }
          return (
            <span key={m.key} className="sl-life-label" data-tone={m.tone} style={{ top, textAlign: m.align === 'center' ? 'center' : m.align === 'end' ? 'right' : 'left', ...side }}>
              <b>{m.label}</b>
              {day(m.date, false)}
            </span>
          )
        })}
      </div>
      <LifelineSteps {...props} className="sr-only" />
      <p className="m-0 flex flex-wrap gap-x-5 gap-y-1 text-[length:var(--sl-text-min)] text-muted">
        {/* La légende ne nomme que ce que la frise montre */}
        {life.marks.some((m) => m.kind === 'milestone') && <span>{tr('◆ jalon')}</span>}
        {life.marks.some((m) => m.kind === 'decision') && <span>{tr('● décision ou arbitrage')}</span>}
        <span>{tr('trait plein : fait ({progress} %)', { progress: props.progress })}</span>
        {life.forecast !== null && props.forecastEnd && (
          <span className="text-swell">{tr('pointillé : fin projetée au {date}, +{n} j', { date: day(props.forecastEnd), n: slip })}</span>
        )}
      </p>
    </div>
  )
}

/** La même frise en liste, du plus ancien au plus lointain : au téléphone, et pour les lecteurs d'écran. */
export function LifelineSteps({ className, ...props }: LifelineProps & { className?: string }) {
  const life = lifeline({ ...props, rows: 1 })
  if (!life) return null
  type Step = { key: string; date: string; code?: string | null; label: string; kind: LifeMark['kind']; tone: LifeMark['tone'] | 'today'; href?: string; note?: string }
  // Le texte complet s'il tient en deux lignes (question d'un arbitrage), sinon le libellé court
  const steps: Step[] = life.marks.map((m) => ({ key: m.key, date: m.date, code: m.code, label: m.title && m.title.length <= 90 ? m.title : m.label, kind: m.kind, tone: m.tone, href: m.href }))
  if (life.today !== null) steps.push({ key: 'today', date: props.today, label: tr('Aujourd’hui · {progress} % fait', { progress: props.progress }), kind: 'decision', tone: 'today' })
  if (life.forecast !== null && props.forecastEnd)
    steps.push({ key: 'forecast', date: props.forecastEnd, label: tr('Fin projetée'), kind: 'milestone', tone: 'swell', note: tr('+{n} j', { n: props.slipDays ?? 0 }) })
  steps.sort((a, b) => a.date.localeCompare(b.date))
  return (
    <ol className={className ?? 'sl-life-list'}>
      {steps.map((s) => (
        <li key={s.key} data-today={s.tone === 'today' ? '' : undefined}>
          <span aria-hidden="true" className="sl-life-pt" data-kind={s.kind} data-tone={s.tone === 'today' ? undefined : s.tone} />
          <span className="sl-life-label" data-tone={s.tone === 'today' ? undefined : s.tone}>
            <b><CodeMark code={s.code} />{s.href ? <a href={s.href} className="text-inherit no-underline">{s.label}</a> : s.label}</b>
            {day(s.date)}
            {s.note ? ` · ${s.note}` : ''}
          </span>
        </li>
      ))}
    </ol>
  )
}
