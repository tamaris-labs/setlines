/**
 * Instances (lot L8) : libellés, et support de séance mis en diapositives. Module pur : les
 * mêmes diapositives servent à l'écran, au PDF et au PowerPoint, sans ressaisie.
 */
import { plainText } from './richText'
import type { DecisionOut, MeetingKind, MeetingStatus, Support, Weather } from '../api'
import { escapeXml, type Palette } from './exports'
import { lang, monthsShort, tr } from './i18n'
import { euros } from './format'
import { coded } from './codes'

export const kindLabel: Record<MeetingKind, string> = { copil: tr('Copil (comité de pilotage)'), coproj: tr('Comité de projet'), team: tr('Point d\'équipe') }
export const kindMeaning: Record<MeetingKind, string> = {
  copil: tr('Comité de pilotage : arbitrer, décider, valider les grandes étapes'),
  coproj: tr('Comité de projet : suivre l\'avancement, lever les blocages'),
  team: tr('Point d\'équipe : se coordonner sur la semaine'),
}
export const statusLabel: Record<MeetingStatus, string> = {
  planned: tr('En préparation'),
  held: tr('Tenue : support figé'),
  closed: tr('Compte rendu validé'),
}
export const retentionLabel = {
  validation: tr('Supprimé à la validation du compte rendu'),
  '30': tr('Conservé 30 jours'),
  '90': tr('Conservé 90 jours'),
  keep: tr('Conservé avec la séance'),
} as const

const weatherWord: Record<Weather, string> = { calm: tr('Calme'), swell: tr('Houle'), rough: tr('Grosse mer') }
const severityWord: Record<string, string> = { low: tr('risque faible'), medium: tr('risque moyen'), high: tr('risque fort'), critical: tr('risque critique') }

const MONTHS = monthsShort()
/** « 1er juil. » en français (audit pilote 0.1.10, M8 ; N35) */
const dayNo = (d: number) => (d === 1 && lang() !== 'en' ? '1er' : String(d))

export function frDate(iso: string | null | undefined, withYear = true): string {
  if (!iso) return '—'
  // Une date et heure (séance) se lit dans le fuseau du navigateur : 00:30 à Paris reste le jour même
  if (iso.length > 10) {
    const t = new Date(iso)
    if (!Number.isNaN(t.getTime())) return `${dayNo(t.getDate())} ${MONTHS[t.getMonth()]}${withYear ? ` ${t.getFullYear()}` : ''}`
  }
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  return `${dayNo(d)} ${MONTHS[m - 1]}${withYear ? ` ${y}` : ''}`
}

// Même écriture que le reste de l'application (« €1.6M » en anglais, 0.1.13)
const money = (v: number) => euros(v)

export type Tone = 'calm' | 'swell' | 'rough' | 'muted' | undefined

export interface Line {
  text: string
  /** Précision à droite (date, chiffre) */
  aside?: string
  tone?: Tone
}

export interface Slide {
  title: string
  /** Grand chiffre ou mot mis en avant (météo, avancement) */
  lead?: { value: string; label: string; tone?: Tone }[]
  lines: Line[]
  empty?: string
}

const PER_SLIDE = 8

/** Coupe une liste trop longue en plusieurs diapositives « (suite) ». */
function paginate(title: string, lines: Line[], empty: string): Slide[] {
  if (!lines.length) return [{ title, lines: [], empty }]
  const out: Slide[] = []
  for (let i = 0; i < lines.length; i += PER_SLIDE)
    out.push({ title: i ? `${title} (suite)` : title, lines: lines.slice(i, i + PER_SLIDE) })
  return out
}

export interface SupportMeta {
  title: string
  project: string
  scheduledAt: string
  location: string | null
  /** Support figé : date ; en direct : null */
  frozenAt: string | null
}

/** Le support de séance en diapositives, dans l'ordre d'un comité. */
export function supportSlides(s: Support, meta: SupportMeta): Slide[] {
  const slides: Slide[] = []
  const when = new Date(meta.scheduledAt)
  slides.push({
    title: meta.title,
    lines: [
      { text: meta.project },
      { text: tr('Séance du {frDate} à {padStart} h {padStart2}{v}', { frDate: frDate(meta.scheduledAt), padStart: String(when.getHours()).padStart(2, '0'), padStart2: String(when.getMinutes()).padStart(2, '0'), v: meta.location ? ` · ${meta.location}` : '' }) },
      {
        text: meta.frozenAt ? tr('Support figé le {frDate}', { frDate: frDate(meta.frozenAt) }) : tr('Support en direct, généré le {frDate}', { frDate: frDate(s.generated_at) }),
        tone: 'muted',
      },
    ],
  })

  const p = s.project
  const lead: Slide['lead'] = [
    { value: weatherWord[p.weather], label: tr('Météo'), tone: p.weather },
    { value: `${p.progress} %`, label: tr('Avancement') },
  ]
  if (s.budget)
    lead.push({
      value: money(s.budget.planned),
      label: s.budget.planned ? tr('Budget · {round} % engagé', { round: Math.round((100 * s.budget.committed) / s.budget.planned) }) : tr('Budget'),
    })
  const lines: Line[] = []
  if (p.weather_comment) lines.push({ text: tr('« {comment} »', { comment: p.weather_comment }), aside: p.weather_at ? frDate(p.weather_at) : undefined })
  lines.push({ text: tr('Du {frDate} au {frDate2}', { frDate: frDate(p.start_date), frDate2: frDate(p.end_date) }), tone: 'muted' })
  if (p.manager) lines.push({ text: tr('Responsable : {manager}', { manager: p.manager }), tone: 'muted' })
  slides.push({ title: tr('Météo et avancement'), lead, lines })

  if (s.children.length)
    slides.push(
      ...paginate(
        tr('Sous-projets'),
        s.children.map((c) =>
          // Sous-projet confidentiel masqué : nommé, jamais détaillé
          c.weather === null
            ? { text: c.name, aside: tr('compté dans les totaux'), tone: 'muted' as const }
            : {
                text: c.name,
                aside: `${weatherWord[c.weather]} · ${c.progress} %${c.budget_planned !== null ? ` · ${money(c.budget_planned)}` : ''}`,
                tone: c.weather === 'calm' ? undefined : c.weather,
              },
        ),
        '',
      ),
    )

  slides.push(
    ...paginate(
      tr('Jalons'),
      s.milestones.map((m) => ({
        text: `${coded(m)}${m.protected ? tr(' (date protégée)') : ''}`,
        aside: m.done ? 'atteint' : m.late ? tr('menacé : prévu le {frDate}, dû le {frDate2}', { frDate: frDate(m.planned, false), frDate2: frDate(m.due, false) }) : frDate(m.planned),
        tone: m.done ? 'calm' : m.late ? 'rough' : undefined,
      })),
      tr('Aucun jalon.'),
    ),
  )

  // Support enrichi (rc.10, lot R4) : les risques critiques d'abord, sur leur propre page
  const critical = (s.risks ?? []).filter((r) => r.zone === 'critical')
  if (critical.length)
    slides.push(
      ...paginate(
        tr('Risques critiques'),
        critical.map((r) => ({
          text: r.label + (r.action ? ` — ${plainText(r.action)}` : ''),
          aside: tr('criticité {criticality}{v}', { criticality: r.criticality, v: r.state === 'occurred' ? tr(' · survenu') : '' }),
          tone: 'rough' as Tone,
        })),
        '',
      ),
    )

  if (s.risks !== null)
    slides.push(
      ...paginate(
        tr('Risques ouverts'),
        s.risks.map((r) => ({
          text: r.label + (r.action ? ` — ${plainText(r.action)}` : ''),
          aside: severityWord[r.severity] ?? r.severity,
          tone: r.severity === 'high' || r.severity === 'critical' ? 'rough' : r.severity === 'medium' ? 'swell' : undefined,
        })),
        tr('Aucun risque ouvert.'),
      ),
    )

  slides.push(
    ...paginate(
      tr('Actions en cours'),
      s.actions.map((a) => ({
        text: a.text,
        aside: `${a.owner ?? tr('sans porteur')}${a.due_date ? ` · ${frDate(a.due_date, false)}` : ''}`,
        tone: a.late ? 'rough' : undefined,
      })),
      tr('Aucune action en cours.'),
    ),
  )

  const decisionLines: Line[] = [
    ...s.decisions_expected.map((d) => ({ text: tr('À décider : {d}', { d }), tone: 'swell' as Tone })),
    ...s.decisions.map((d) => ({ text: d.text, aside: frDate(d.decided_on), tone: 'muted' as Tone })),
  ]
  slides.push(...paginate(tr('Décisions'), decisionLines, tr('Aucune décision attendue.')))
  return slides
}

/** Coupe un texte en lignes d'au plus `max` caractères, sans couper les mots. */
export function wrap(text: string, max: number): string[] {
  const words = text.split(/\s+/).filter(Boolean)
  const out: string[] = []
  let line = ''
  for (const w of words) {
    if (!line) line = w
    else if ((line + ' ' + w).length <= max) line += ' ' + w
    else {
      out.push(line)
      line = w
    }
  }
  if (line) out.push(line)
  return out
}

const toneColor = (p: Palette, tone: Tone) =>
  tone === 'calm' ? p.calm : tone === 'swell' ? p.swell : tone === 'rough' ? p.rough : tone === 'muted' ? p.muted : p.ink

/** Une diapositive 16:9 en SVG (pour le PDF), dans la palette du style. */
export function slideSvg(slide: Slide, p: Palette, page: number, total: number, footer: string, width = 1600): { svg: string; width: number; height: number } {
  const height = Math.round((width * 9) / 16)
  const m = 80
  const out: string[] = [`<rect width="${width}" height="${height}" fill="${p.bg}"/>`]
  const text = (x: number, y: number, body: string, attrs: string) => out.push(`<text x="${x}" y="${y}" ${attrs}>${escapeXml(body)}</text>`)
  out.push(`<rect x="0" y="0" width="12" height="${height}" fill="${p.accent}"/>`)
  text(m, m + 40, slide.title, `font-family="${escapeXml(p.fontDisplay)}" font-size="52" fill="${p.ink}"`)
  let y = m + 110
  if (slide.lead?.length) {
    const w = (width - 2 * m) / slide.lead.length
    slide.lead.forEach((l, i) => {
      const x = m + i * w
      out.push(`<rect x="${x}" y="${y}" width="${w - 24}" height="150" rx="16" fill="${p.sunken}"/>`)
      text(x + 28, y + 50, l.label, `font-size="24" fill="${p.muted}"`)
      text(x + 28, y + 115, l.value, `font-size="56" font-weight="600" fill="${toneColor(p, l.tone)}"`)
    })
    y += 200
  }
  if (!slide.lines.length && slide.empty) text(m, y + 30, slide.empty, `font-size="30" fill="${p.muted}"`)
  for (const line of slide.lines) {
    const asideW = line.aside ? Math.min(560, line.aside.length * 15 + 20) : 0
    const chars = Math.floor((width - 2 * m - asideW) / 15.5)
    const rows = wrap(line.text, chars).slice(0, 2)
    out.push(`<circle cx="${m + 8}" cy="${y + 20}" r="6" fill="${toneColor(p, line.tone)}"/>`)
    rows.forEach((r, i) => text(m + 30, y + 30 + i * 36, r, `font-size="30" fill="${line.tone === 'muted' ? p.muted : p.ink}"`))
    if (line.aside) text(width - m, y + 30, line.aside, `font-size="24" fill="${toneColor(p, line.tone === 'muted' ? 'muted' : line.tone ?? 'muted')}" text-anchor="end"`)
    y += rows.length * 36 + 22
  }
  text(m, height - 40, footer, `font-size="20" fill="${p.muted}"`)
  text(width - m, height - 40, `${page} / ${total}`, `font-size="20" fill="${p.muted}" text-anchor="end"`)
  return {
    svg: `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" font-family="${escapeXml(p.fontBody)}">${out.join('')}</svg>`,
    width,
    height,
  }
}

/** Registre des décisions en lignes CSV. */
export function decisionRows(decisions: DecisionOut[]): (string | null)[][] {
  return [
    [tr('Code'), tr('Date'), tr('Décision'), tr('Instance'), tr('Statut'), tr('Auteur')],
    ...decisions.map((d) => [d.code ?? null, d.decided_on, d.text, d.meeting ?? tr('Hors instance'), d.replaced ? tr('Remplacée') : tr('En vigueur'), d.author]),
  ]
}
