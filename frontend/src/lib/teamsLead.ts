/**
 * Phrase d'état de la liste des équipes (revue du design, 0.1.18) : le verdict avant la liste.
 * « 1 équipe au-dessus de sa capacité ce mois : Bâtiments (127 %). 5 tâches en retard. » Module pur.
 */
import { tr } from './i18n'

export interface TeamLoadRow {
  name: string
  load: number | null
  capacity: number | null
  late: number
}

export const loadPercent = (t: Pick<TeamLoadRow, 'load' | 'capacity'>) => (t.load !== null && t.capacity ? Math.round((t.load / t.capacity) * 100) : null)

export function teamsLead(rows: TeamLoadRow[]): { text: string; tone?: 'rough' }[] {
  if (!rows.length) return []
  const over = rows
    .map((t) => ({ name: t.name, pct: loadPercent(t) }))
    .filter((t): t is { name: string; pct: number } => t.pct !== null && t.pct > 100)
    .sort((a, b) => b.pct - a.pct)
  const late = rows.reduce((s, t) => s + t.late, 0)
  const names = over
    .slice(0, 3)
    .map((t) => `${t.name} (${t.pct} %)`)
    .join(', ')
  const first = !over.length
    ? { text: tr('Aucune équipe au-dessus de sa capacité ce mois.') }
    : {
        text:
          over.length === 1
            ? tr('1 équipe au-dessus de sa capacité ce mois : {names}.', { names })
            : tr('{n} équipes au-dessus de leur capacité ce mois : {names}{more}.', { n: over.length, names, more: over.length > 3 ? '…' : '' }),
        tone: 'rough' as const,
      }
  const second = !late ? { text: tr('Aucune tâche en retard.') } : { text: late === 1 ? tr('1 tâche en retard.') : tr('{n} tâches en retard.', { n: late }), tone: 'rough' as const }
  return [first, second]
}
