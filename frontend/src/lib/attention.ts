import { plainText } from './richText'
import type { AttentionCheck, ChildAttention, Milestone, ProjectDetail } from '../api'
import { day, daysBetween } from './format'
import { planPath, projectPath } from './router'
import { actionOverdue, risksToHandle } from './risks'
import { tr } from './i18n'
import { isQuiet } from './weather'

/**
 * « À traiter » de la synthèse du projet (audit du 30 octobre, A03). Logique sans interface :
 * ce qui attend, où l'ouvrir, et ce qui a été vérifié quand rien n'attend. Tout vient de la fiche,
 * déjà filtrée par l'API selon les droits de la personne.
 */
export interface HandleItem {
  key: string
  what: string
  detail: string
  href: string
  link: string
  tone: 'rough' | 'swell'
  /** Ligne rangée (revue du design, 0.1.18, règle 5) : un titre, deux précisions au plus, une date proche */
  title: string
  /** Code de l'objet cité (règle des codes courts, 1.2.1) : actions, arbitrages, jalons et risques */
  code?: string | null
  meta: string[]
  /** Sous-projet d'un programme d'où vient la ligne, avec son code (1.2.1) */
  project?: { code?: string | null; name: string }
  when?: string
  /** Attend une décision : « Décider » sur place */
  decide?: boolean
  /** En retard : compté dans la phrase d'état */
  late?: boolean
}

/** Jalon en retard, dans l'un des deux sens définis (docs/fonctionnalites.md) */
export function milestoneDelay(m: Milestone): { what: string; detail: string } | null {
  if (m.done) return null
  if (m.overdue) {
    const threatened = m.protected && m.late ? tr(' · date protégée du {day}', { day: day(m.due_date, false) }) : ''
    return { what: tr('Jalon non atteint, date passée'), detail: tr('{name} (prévu le {day}){threatened}', { name: m.name, day: day(m.planned_date), threatened }) }
  }
  if (m.late) {
    const after = m.planned_date > m.due_date
    return {
      what: tr('Date protégée menacée'),
      detail: after
        ? tr('{name} : prévu le {day}, après sa date due du {day2}', { name: m.name, day: day(m.planned_date, false), day2: day(m.due_date) })
        : tr('{name} : la fin du projet dépasse sa date due du {day}', { name: m.name, day: day(m.due_date) }),
    }
  }
  return null
}

const CHECK_PHRASE: Record<AttentionCheck, string> = {
  actions: tr('aucune action échue'),
  arbitrations: tr('aucun arbitrage en attente'),
  milestones: tr('aucun jalon en retard'),
  risks: tr('aucun risque critique ni action de risque échue'),
}
const CHECK_ORDER: AttentionCheck[] = ['actions', 'arbitrations', 'milestones', 'risks']

/** Contrôles faits pour cette personne ; sans réponse de l'API, seulement ceux de la fiche. */
function checksOf(p: ProjectDetail): AttentionCheck[] {
  if (p.attention) return p.attention.checked
  return p.access.can_see_risks ? ['milestones', 'risks'] : ['milestones']
}

/** Phrase quand rien n'attend : dit ce qui a été vérifié, et à quelle date. */
export function quietSentence(p: ProjectDetail): string {
  const checked = new Set(checksOf(p))
  const parts = CHECK_ORDER.filter((c) => checked.has(c)).map((c) => CHECK_PHRASE[c])
  const text = parts.join(', ')
  const when = p.attention ? tr(' au {day}', { day: day(p.attention.today) }) : ''
  // Un programme répond pour ses projets : la phrase dit qu'ils ont été regardés (0.1.18)
  const n = p.children_attention?.length ?? 0
  if (n > 1) return tr('Vérifié{when} dans les {n} projets en cours du programme : {text}.', { when, n, text })
  return tr('Vérifié{when} : {text}.', { when, text })
}

/** Ce que les règles de « À traiter » lisent d'une fiche : un projet, ou un sous-projet vu de son programme. */
type Handled = Pick<ProjectDetail, 'id' | 'status' | 'milestones' | 'risks' | 'attention'> & {
  can_see_risks: boolean
  leaf: boolean
  last_news: string | null | undefined
}

const ofChild = (c: ChildAttention): Handled => ({ ...c, leaf: true })

/**
 * « À traiter » d'une fiche. Pour un programme, ce qui attend dans ses sous-projets s'y ajoute,
 * chaque ligne nommant son projet et ouvrant sa fiche (0.1.18) : un programme ne dit plus
 * « rien n'attend » quand un de ses projets a un arbitrage en retard.
 */
export function toHandle(p: ProjectDetail, browserToday: string): HandleItem[] {
  const own = handleOf(
    { ...p, can_see_risks: p.access.can_see_risks, leaf: !p.children.length, last_news: p.weather_history[0]?.created_at ?? p.launched_at },
    browserToday,
  )
  const below = (p.children_attention ?? []).flatMap((c) =>
    handleOf(ofChild(c), browserToday).map((i) => ({ ...i, key: `${c.id}${i.key}`, meta: i.meta.slice(0, 1), project: { code: c.code, name: c.name } })),
  )
  // Les retards d'abord, puis l'ordre des projets
  return [...own, ...below.filter((i) => i.late), ...below.filter((i) => !i.late)]
}

/** Le projet lui-même est-il « Sans nouvelles » ? Même règle que « À traiter » ; la météo devient
 *  alors l'action pleine de sa fiche pour qui la donne (règle des actions par défaut, 0.8.3). */
export const withoutNews = (p: ProjectDetail, browserToday: string) => toHandle(p, browserToday).some((i) => i.key === 'news')

function handleOf(p: Handled, browserToday: string): HandleItem[] {
  const items: HandleItem[] = []
  const today = p.attention?.today ?? browserToday
  const base = projectPath(p.id)
  for (const a of p.attention?.overdue_actions ?? [])
    items.push({
      key: `a${a.id}`,
      what: tr('Action échue'),
      detail: tr('{text} · {v} · échue le {day}', { text: a.text, v: a.owner ?? tr('sans porteur'), day: day(a.due_date, false) }),
      href: `${base}?onglet=instances&action=${a.id}`,
      link: tr('Gouvernance › Actions'),
      tone: 'rough',
      title: a.text,
      code: a.code,
      meta: [a.owner ?? tr('sans porteur')],
      when: day(a.due_date, false),
      late: true,
    })
  for (const r of p.attention?.pending_arbitrations ?? [])
    items.push({
      key: `q${r.id}`,
      what: r.late ? tr('Arbitrage en retard') : tr('Arbitrage en attente'),
      detail: `${plainText(r.question)} · ${r.recipient} · ${r.late ? tr('attendu le') : tr('pour le')} ${day(r.due_date, false)}`,
      href: `${base}?onglet=arbitrages&arbitrage=${r.id}`,
      link: tr('Gouvernance › Arbitrages'),
      tone: r.late ? 'rough' : 'swell',
      title: plainText(r.question),
      code: r.code,
      meta: [r.recipient],
      when: day(r.due_date, false),
      decide: true,
      late: r.late,
    })
  for (const m of p.milestones) {
    const delay = milestoneDelay(m)
    if (delay)
      items.push({
        key: `m${m.id}`,
        ...delay,
        href: `${planPath(p.id)}?tache=${m.id}`,
        link: tr('Planning'),
        tone: 'rough',
        title: m.name,
        code: m.code,
        meta: [],
        when: day(m.overdue ? m.planned_date : m.due_date, false),
        late: true,
      })
  }
  if (p.can_see_risks)
    for (const { risk: r, why } of risksToHandle(p.risks, today))
      items.push({
        key: `r${r.id}`,
        what: why === 'critical' ? tr('Risque critique') : tr('Action de risque échue'),
        detail:
          tr('{label} · criticité {criticality} · {v}', { label: r.label, criticality: r.criticality, v: r.owner?.name ?? tr('sans porteur') }) +
          (actionOverdue(r, today) ? tr(' · action échue le {day}', { day: day(r.due_date as string, false) }) : ''),
        href: `${base}?onglet=risques`,
        link: tr('Gouvernance › Risques'),
        tone: why === 'critical' ? 'rough' : 'swell',
        title: r.label,
        code: r.code,
        meta: [tr('criticité {criticality}', { criticality: r.criticality }), r.owner?.name ?? tr('sans porteur')],
        when: actionOverdue(r, today) ? day(r.due_date as string, false) : undefined,
        late: actionOverdue(r, today),
      })
  // Le lancement vaut des nouvelles : pas de « Sans nouvelles » le lendemain (audit formateur, M4)
  const last = p.last_news ?? undefined
  const quiet = last ? daysBetween(last.slice(0, 10), today) : null
  // Un programme n'a pas de météo à déclarer : la sienne se calcule (audit élus 0.1.11, A2)
  if (p.status === 'active' && p.leaf && isQuiet(quiet))
    items.push({
      key: 'news',
      what: tr('Sans nouvelles'),
      detail: quiet === null ? tr('aucune météo déclarée') : tr('météo déclarée il y a {quiet} jours', { quiet }),
      href: base,
      link: tr('Synthèse'),
      tone: 'swell',
      title: quiet === null ? tr('Aucune météo déclarée') : tr('Météo déclarée il y a {quiet} jours', { quiet }),
      meta: [],
    })
  return items
}
