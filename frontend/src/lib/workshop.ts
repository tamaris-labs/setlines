/**
 * Atelier de décision, version pilote (ambition de design, étape 3). Module pur : compare des
 * options (scénarios Peak simulés) au plan validé et écrit la phrase de synthèse par gabarit,
 * sans IA (décision du 29 octobre). Toute la phrase vient des chiffres : rien d'inventé.
 */
import type { PeakCoverage, PeakView } from '../api'
import { tr, locale } from './i18n'
import { coded } from './codes'

export interface OptionFacts {
  name: string
  conflicts: number
  shifted: number
  delayWeeks: number
  gainWeeks: number
  unplannable: number
  /** Renfort propre à l'option : jours ajoutés, et coût s'il est chiffré et visible */
  boostDays: number
  boostCost: number | null
  stopped: string[]
  suspended: string[]
  /** Le projet le plus repoussé par rapport au plan validé, s'il y en a un */
  worst: { id: string; code?: string | null; name: string; weeks: number } | null
  /** Projets dont la fin ou l'état change par rapport au plan validé */
  changed: { id: string; name: string; base: string | null; option: string | null; state: string; baseState: string }[]
  /** Sur quoi reposent les chiffres de l'option (0.5.2) */
  coverage?: PeakCoverage
}

const days = (a: string, b: string) => (new Date(b).getTime() - new Date(a).getTime()) / 86_400_000

/** Faits d'une option, comparée au plan validé (vue de Peak sans scénario). */
export function facts(name: string, base: PeakView, option: PeakView): OptionFacts {
  const before = new Map(base.projects.map((p) => [p.id, p]))
  const changed: OptionFacts['changed'] = []
  let worst: OptionFacts['worst'] = null
  for (const p of option.projects) {
    const b = before.get(p.id)
    if (!b || p.masked) continue
    if ((p.end ?? null) !== (b.end ?? null) || p.state !== b.state) {
      changed.push({ id: p.id, name: p.name, base: b.end, option: p.end, state: p.state, baseState: b.state })
      if (p.end && b.end) {
        const w = Math.round(days(b.end, p.end) / 7)
        if (w > 0 && (!worst || w > worst.weeks)) worst = { id: p.id, code: p.code, name: p.name, weeks: w }
      }
    }
  }
  const named = (state: string) => changed.filter((c) => c.state === state && c.baseState !== state).map((c) => c.name)
  return {
    name,
    conflicts: option.summary.conflicts,
    shifted: option.summary.shifted,
    delayWeeks: option.summary.delay_weeks,
    gainWeeks: option.summary.gain_weeks,
    unplannable: option.summary.unplannable,
    boostDays: option.summary.boost_days ?? 0,
    boostCost: option.summary.boost_cost ?? null,
    stopped: named('stopped'),
    suspended: named('suspended'),
    worst,
    changed,
    coverage: option.coverage,
  }
}

const plural = (n: number, one: string, many: string) => `${n} ${n > 1 ? many : one}`
const euroText = (v: number) => `${Math.round(v).toLocaleString(locale())}\u00a0€`

/** Montants : retirés d'un texte destiné à quelqu'un d'autre (demande d'arbitrage). */
export interface TextOptions {
  amounts?: boolean
}

/** Une option en une proposition : conflits (équipe × mois), effet le plus fort, ce qui s'arrête. */
export function clause(f: OptionFacts, opts: TextOptions = {}): string {
  const amounts = opts.amounts ?? true
  const parts: string[] = []
  parts.push(
    f.conflicts
      ? tr('laisse {plural} sur dates protégées', { plural: plural(f.conflicts, tr('mois d’équipe en surcharge'), tr('mois d’équipe en surcharge')) })
      : tr('ne laisse aucun mois d’équipe en surcharge sur dates protégées'),
  )
  if (f.worst) parts.push(tr('repousse « {name} » de {plural}', { name: coded(f.worst), plural: plural(f.worst.weeks, 'semaine', 'semaines') }))
  else if (f.gainWeeks) parts.push(tr('fait gagner {plural} au total', { plural: plural(f.gainWeeks, 'semaine', 'semaines') }))
  else parts.push(tr('ne décale aucun projet'))
  if (f.stopped.length) parts.push(tr('arrête {join}', { join: f.stopped.map((n) => `«\u00a0${n}\u00a0»`).join(', ') }))
  if (f.suspended.length) parts.push(`suspend ${f.suspended.map((n) => `«\u00a0${n}\u00a0»`).join(', ')}`)
  if (f.boostDays) parts.push(tr('avec un renfort de {toLocaleString} jours{v}', { toLocaleString: f.boostDays.toLocaleString(locale()), v: f.boostCost && amounts ? ` (${euroText(f.boostCost)})` : '' }))
  if (f.unplannable) parts.push(tr('{plural} non planifiable{v}', { plural: plural(f.unplannable, tr('projet reste'), tr('projets restent')), v: f.unplannable > 1 ? 's' : '' }))
  return `«\u00a0${f.name}\u00a0» ${parts.join(', ')}`
}

/** La phrase de synthèse de l'atelier : chaque option, puis ce qui les départage. */
export function synthesis(baseConflicts: number, options: OptionFacts[], opts: TextOptions = {}): string {
  const text = compared(baseConflicts, options, opts)
  // Chiffres partiels (0.5.2) : la phrase le dit, avec le seuil
  const partial = options.filter((o) => o.coverage?.partial).map((o) => `« ${o.name} »`)
  if (!text || !partial.length) return text
  return `${text} ${tr('Chiffres partiels pour {names} : moins de {threshold} % des projets ont une charge ou un budget saisis.', { names: partial.join(', '), threshold: options.find((o) => o.coverage?.partial)?.coverage?.threshold ?? 80 })}`
}

function compared(baseConflicts: number, options: OptionFacts[], opts: TextOptions): string {
  if (!options.length) return ''
  const sentence = details(options, opts)
  const v = verdictOf(baseConflicts, options)
  return v ? `${sentence} ${v}` : sentence
}

/** Le détail chiffré des options, une proposition par option. */
function details(options: OptionFacts[], opts: TextOptions = {}): string {
  return options.map((o) => clause(o, opts)).join(' ; ') + '.'
}

/** Ce qui départage les deux options, en une phrase ; vide sans deux options. */
function verdictOf(baseConflicts: number, options: OptionFacts[]): string {
  if (options.length < 2) return ''
  const [a, b] = options
  if (a.conflicts !== b.conflicts) {
    const best = a.conflicts < b.conflicts ? a : b
    return tr('« {name} » tient mieux les dates protégées (plan validé : {plural}).', { name: best.name, plural: plural(baseConflicts, tr('mois d’équipe en surcharge'), tr('mois d’équipe en surcharge')) })
  }
  if (a.delayWeeks !== b.delayWeeks) {
    const best = a.delayWeeks < b.delayWeeks ? a : b
    return tr('À conflits égaux, « {name} » retarde moins le portefeuille.', { name: best.name })
  }
  if (a.gainWeeks !== b.gainWeeks) {
    const best = a.gainWeeks > b.gainWeeks ? a : b
    return tr('À conflits et retards égaux, « {name} » fait gagner le plus de temps.', { name: best.name })
  }
  return tr('Les deux options se valent sur les dates : le choix tient à d\'autres critères.')
}

/**
 * En-tête de l'atelier (revue des parcours 0.9.2) : le verdict court en phrase de tête, le détail
 * dessous en texte courant ; la phrase de huit lignes au téléphone répétait les chiffres de la page.
 * Avec une seule option, le détail sert de tête.
 */
export function workshopLead(baseConflicts: number, options: OptionFacts[], opts: TextOptions = {}): { lead: string; detail: string } {
  if (!options.length) return { lead: '', detail: '' }
  const v = verdictOf(baseConflicts, options)
  const full = synthesis(baseConflicts, options, opts)
  if (!v) return { lead: full, detail: '' }
  return { lead: v, detail: full.replace(v, '').replace(/\s{2,}/g, ' ').trim() }
}

/** Une option, réécrite pour une demande d'arbitrage : délai et charge en clair. */
export function asArbitrationOption(f: OptionFacts): { label: string; delay: string; load: string; cost?: string } {
  const delay = f.worst
    ? tr('Repousse « {name} » de {plural} ; retard cumulé {delayWeeks} sem.', { name: coded(f.worst), plural: plural(f.worst.weeks, 'semaine', 'semaines'), delayWeeks: f.delayWeeks })
    : f.gainWeeks
      ? tr('Fait gagner {plural} au total', { plural: plural(f.gainWeeks, 'semaine', 'semaines') })
      : tr('Aucun projet décalé')
  const extra = [
    f.stopped.length ? tr('arrête {join}', { join: f.stopped.join(', ') }) : '',
    f.suspended.length ? `suspend ${f.suspended.join(', ')}` : '',
  ].filter(Boolean)
  const load =
    (f.conflicts ? tr('{plural} sur dates protégées', { plural: plural(f.conflicts, tr('mois d’équipe en surcharge'), tr('mois d’équipe en surcharge')) }) : tr('Aucun mois d’équipe en surcharge sur dates protégées')) +
    (extra.length ? ` ; ${extra.join(' ; ')}` : '')
  const out: { label: string; delay: string; load: string; cost?: string } = { label: f.name.slice(0, 300), delay: delay.slice(0, 300), load: load.slice(0, 300) }
  if (f.boostDays) out.cost = tr('Renfort de {toLocaleString} jours{v}', { toLocaleString: f.boostDays.toLocaleString(locale()), v: f.boostCost ? ` : ${euroText(f.boostCost)}` : tr(' (non chiffré)') })
  return out
}
