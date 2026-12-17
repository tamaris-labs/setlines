import type { ProjectDetail, Weather } from '../api'
import { coded } from './codes'
import { day, euros } from './format'
import { tr } from './i18n'
import { statePhrase } from './statePhrase'

const weatherWord: Record<Weather, () => string> = {
  calm: () => tr('Calme'),
  swell: () => tr('Houle'),
  rough: () => tr('Grosse mer'),
}

/**
 * Fiche d'une page d'un projet (0.1.17, E19), en Markdown, imprimée en PDF par le navigateur : la
 * phrase d'état à diffuser, puis où en est le projet, ses prochains jalons, son budget et ses
 * risques majeurs. Pure : ne reprend que ce que la fiche du projet donne déjà à la personne
 * (montants et risques absents pour qui ne les voit pas).
 */
export function projectSheet(
  p: ProjectDetail,
  opts: { today: string; progress: number; weather: Weather; forecastEnd?: string | null; slipDays?: number; planned?: number | null; committed?: number | null; spent?: number | null },
): string {
  const out: string[] = []
  out.push(statePhrase({ code: p.code, name: p.name, weather: opts.weather, progress: opts.progress, end: p.end_date, forecastEnd: opts.forecastEnd, slipDays: opts.slipDays }))
  if (p.objective) out.push(`**${tr('Description et objectif')}** : ${p.objective.replace(/\s+/g, ' ').trim()}`)

  out.push(`## ${tr('Où en est le projet')}`)
  const facts = [
    `${tr('Responsable')} : ${p.manager || tr('à désigner')}`,
    `${tr('État')} : ${weatherWord[opts.weather]()}, ${opts.progress} % ${tr('réalisé')}`,
    `${tr('Dates')} : ${p.start_date ? day(p.start_date) : '—'} → ${p.end_date ? day(p.end_date) : '—'}`,
  ]
  if ((opts.slipDays ?? 0) > 0 && opts.forecastEnd)
    facts.push(tr('Au rythme constaté : fin le {date} (+{n} j)', { date: day(opts.forecastEnd), n: opts.slipDays ?? 0 }))
  const last = p.weather_history[0]
  if (last?.comment) facts.push(`${tr('Dernières nouvelles')} (${day(last.created_at.slice(0, 10))}) : ${last.comment.replace(/\s+/g, ' ').trim()}`)
  out.push(facts.map((f) => `- ${f}`).join('\n'))

  const next = p.milestones
    .filter((m) => !m.done)
    .sort((a, b) => a.planned_date.localeCompare(b.planned_date))
    .slice(0, 5)
  if (next.length) {
    out.push(`## ${tr('Prochains jalons')}`)
    out.push(
      next
        .map((m) => {
          const flag = m.late ? ` — **${tr('menacé')}**` : m.overdue ? ` — **${tr('dépassé')}**` : ''
          const due = m.protected && m.due_date !== m.planned_date ? `, ${tr('date due {date}', { date: day(m.due_date) })}` : ''
          return `- ${day(m.planned_date)} : ${coded(m)}${due}${flag}`
        })
        .join('\n'),
    )
  }

  if (p.access.can_see_amounts && opts.planned) {
    out.push(`## ${tr('Budget')}`)
    const lines = [`- ${tr('Prévu')} : ${euros(opts.planned)}`, `- ${tr('Engagé')} : ${euros(opts.committed ?? 0)}`]
    if (opts.spent != null) lines.push(`- ${tr('Dépensé')} : ${euros(opts.spent)}`)
    out.push(lines.join('\n'))
  }

  const risks = p.access.can_see_risks
    ? p.risks.filter((r) => !r.closed).sort((a, b) => b.criticality - a.criticality).slice(0, 3)
    : []
  if (risks.length) {
    out.push(`## ${tr('Risques majeurs')}`)
    out.push(risks.map((r) => `- ${coded({ code: r.code, name: r.label })}${r.action ? ` — ${tr('parade')} : ${r.action.replace(/\s+/g, ' ').trim()}` : ''}`).join('\n'))
  }

  out.push(`*${tr('Fiche du {date}', { date: day(opts.today) })}*`)
  return out.join('\n\n')
}
