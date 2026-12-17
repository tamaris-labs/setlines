/**
 * Exports (lot L7) : le planning en une page lisible (SVG, d'où l'image et le PDF) et les vues
 * tableau en CSV. Module pur : il reçoit les données et la palette, il rend du texte.
 */
import type { Plan, PlanTask } from '../api'
import { coded } from './codes'
import { lang, monthsShort, tr } from './i18n'

export interface Palette {
  bg: string
  surface: string
  sunken: string
  line: string
  ink: string
  muted: string
  accent: string
  calm: string
  swell: string
  rough: string
  fontBody: string
  fontDisplay: string
}

const MONTHS = monthsShort()
const DAY = 86_400_000

export const escapeXml = (text: string) =>
  text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&apos;')

const ms = (iso: string) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`)
const frDate = (iso: string) => {
  const d = new Date(ms(iso))
  return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`
}

/** Lignes dans l'ordre du Gantt : chaque élément de premier niveau suivi de ses enfants. */
export function rowsOf(tasks: PlanTask[]): { task: PlanTask; depth: number }[] {
  const children = new Map<string, PlanTask[]>()
  for (const t of tasks) if (t.parent_id) children.set(t.parent_id, [...(children.get(t.parent_id) ?? []), t])
  const ids = new Set(tasks.map((t) => t.id))
  const out: { task: PlanTask; depth: number }[] = []
  const visit = (t: PlanTask, depth: number) => {
    out.push({ task: t, depth })
    for (const c of children.get(t.id) ?? []) visit(c, depth + 1)
  }
  for (const t of tasks) if (!t.parent_id || !ids.has(t.parent_id)) visit(t, 0)
  return out
}

/** Un jalon est menacé quand sa date prévue dépasse sa date due (même règle que la fiche). */
const late = (t: PlanTask) => t.kind === 'milestone' && !t.done && Boolean(t.due_date) && t.start_date > (t.due_date as string)

export interface GanttPage {
  svg: string
  width: number
  height: number
}

/**
 * Le planning sur une page A4 paysage : titre, frise des mois, une ligne par élément, la date
 * du jour, une légende. La hauteur des lignes s'adapte pour que tout tienne sur la page.
 */
export function ganttSvg(plan: Plan, opts: { today: string; palette: Palette; exportedOn?: string; width?: number }): GanttPage {
  const p = opts.palette
  const width = opts.width ?? 1600
  const height = Math.round(width / Math.SQRT2)
  const margin = 40
  const header = 96
  const legend = 34
  const labelW = Math.round(width * 0.24)
  const rows = rowsOf(plan.tasks)
  const top = margin + header + 28 // sous la frise des mois
  const avail = height - top - margin - legend
  // Tout tient sur la page : au-delà d'une centaine de lignes, le texte devient petit mais reste net
  const rowH = rows.length ? Math.min(28, avail / rows.length) : 28
  const font = Math.max(5, Math.min(14, rowH * 0.55))

  const starts = plan.tasks.map((t) => ms(t.start_date))
  const ends = plan.tasks.map((t) => ms(t.end_date) + DAY)
  const first = new Date(Math.min(...starts, ms(plan.start_date ?? opts.today)))
  const last = new Date(Math.max(...ends, ms(plan.end_date ?? opts.today)))
  const from = Date.UTC(first.getUTCFullYear(), first.getUTCMonth(), 1)
  const to = Date.UTC(last.getUTCFullYear(), last.getUTCMonth() + 1, 1)
  const x0 = margin + labelW
  const x1 = width - margin
  const x = (t: number) => x0 + ((t - from) / (to - from)) * (x1 - x0)

  const out: string[] = []
  const text = (tx: number, ty: number, body: string, attrs = '') =>
    out.push(`<text x="${tx.toFixed(1)}" y="${ty.toFixed(1)}" ${attrs}>${escapeXml(body)}</text>`)

  out.push(`<rect width="${width}" height="${height}" fill="${p.bg}"/>`)
  text(margin, margin + 30, plan.project_name, `font-family="${escapeXml(p.fontDisplay)}" font-size="30" fill="${p.ink}"`)
  const span = plan.start_date && plan.end_date ? tr('du {frDate} au {frDate2} · ', { frDate: frDate(plan.start_date), frDate2: frDate(plan.end_date) }) : ''
  text(
    margin,
    margin + 58,
    tr('Planning · {span}{progress} % réalisé · {length} tâches', { span, progress: plan.progress, length: rows.filter((r) => r.task.kind === 'task').length }),
    `font-size="15" fill="${p.muted}"`,
  )
  text(x1, margin + 30, tr('Setlines · exporté le {frDate}', { frDate: frDate(opts.exportedOn ?? opts.today) }), `font-size="13" fill="${p.muted}" text-anchor="end"`)

  // Frise des mois (trimestres au-delà de deux ans)
  const months = Math.round((to - from) / (30.44 * DAY))
  const step = months > 24 ? 3 : 1
  for (let d = new Date(from); d.getTime() < to; d = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + step, 1))) {
    const gx = x(d.getTime())
    out.push(`<line x1="${gx.toFixed(1)}" y1="${top - 26}" x2="${gx.toFixed(1)}" y2="${top + rows.length * rowH}" stroke="${p.line}" stroke-width="1"/>`)
    const label = step === 3 ? `T${Math.floor(d.getUTCMonth() / 3) + 1} ${String(d.getUTCFullYear()).slice(2)}` : `${MONTHS[d.getUTCMonth()]} ${String(d.getUTCFullYear()).slice(2)}`
    text(gx + 4, top - 10, label, `font-size="12" fill="${p.muted}"`)
  }
  out.push(`<line x1="${margin}" y1="${top}" x2="${x1}" y2="${top}" stroke="${p.line}"/>`)

  rows.forEach(({ task: t, depth }, i) => {
    const y = top + i * rowH
    if (i % 2 === 1) out.push(`<rect x="${margin}" y="${y.toFixed(1)}" width="${x1 - margin}" height="${rowH.toFixed(1)}" fill="${p.sunken}" opacity="0.45"/>`)
    // Code devant le nom (« T-45 Recette ») ; la ligne garde sa longueur, c'est le nom qui se coupe
    const full = coded(t)
    const name = full.length > 60 ? `${full.slice(0, 58)}…` : full
    text(margin + 6 + depth * 14, y + rowH / 2 + font * 0.35, name, `font-size="${font.toFixed(1)}" fill="${p.ink}"${t.kind === 'phase' ? ' font-weight="600"' : ''}`)
    const sx = x(ms(t.start_date))
    const ex = x(ms(t.end_date) + DAY)
    const cy = y + rowH / 2
    if (t.kind === 'milestone') {
      const r = Math.max(4, rowH * 0.3)
      const color = t.done ? p.calm : late(t) ? p.rough : t.protected ? p.swell : p.ink
      out.push(
        `<path d="M${sx.toFixed(1)} ${(cy - r).toFixed(1)} L${(sx + r).toFixed(1)} ${cy.toFixed(1)} L${sx.toFixed(1)} ${(cy + r).toFixed(1)} L${(sx - r).toFixed(1)} ${cy.toFixed(1)} Z" fill="${color}"/>`,
      )
      // Date à droite du losange, ou à gauche s'il est en bout de frise
      const right = sx + r + 70 < width - margin / 2
      text(right ? sx + r + 4 : sx - r - 4, cy + font * 0.35, frDate(t.start_date).replace(/ \d{4}$/, ''), `font-size="${(font * 0.85).toFixed(1)}" fill="${p.muted}"${right ? '' : ' text-anchor="end"'}`)
    } else if (t.kind === 'phase') {
      const h = Math.max(3, rowH * 0.22)
      out.push(`<rect x="${sx.toFixed(1)}" y="${(cy - h / 2).toFixed(1)}" width="${Math.max(2, ex - sx).toFixed(1)}" height="${h.toFixed(1)}" rx="${(h / 2).toFixed(1)}" fill="${p.ink}"/>`)
    } else {
      const h = Math.max(5, rowH * 0.56)
      const w = Math.max(2, ex - sx)
      const stroke = t.vendor ? ` stroke="${p.swell}" stroke-width="1.5"` : ''
      out.push(`<rect x="${sx.toFixed(1)}" y="${(cy - h / 2).toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}" rx="3" fill="${p.surface}"${stroke}/>`)
      out.push(`<rect x="${sx.toFixed(1)}" y="${(cy - h / 2).toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}" rx="3" fill="${p.accent}" opacity="0.25"/>`)
      if (t.progress > 0)
        out.push(`<rect x="${sx.toFixed(1)}" y="${(cy - h / 2).toFixed(1)}" width="${((w * t.progress) / 100).toFixed(1)}" height="${h.toFixed(1)}" rx="3" fill="${t.progress >= 100 ? p.calm : p.accent}"/>`)
    }
  })

  // Aujourd'hui
  const now = ms(opts.today)
  if (now >= from && now <= to) {
    const tx = x(now)
    out.push(`<line x1="${tx.toFixed(1)}" y1="${top - 26}" x2="${tx.toFixed(1)}" y2="${top + rows.length * rowH}" stroke="${p.rough}" stroke-width="1.5" stroke-dasharray="4 3"/>`)
    text(tx + 4, top - 26 + 10, tr('aujourd’hui'), `font-size="11" fill="${p.rough}"`)
  }

  // Légende
  const ly = height - margin - 8
  const items: [string, string][] = [
    [p.accent, tr('Tâche (partie pleine : réalisé)')],
    [p.ink, tr('Phase · jalon')],
    [p.swell, tr('Date protégée · prestataire')],
    [p.rough, tr('Jalon menacé · aujourd’hui')],
    [p.calm, tr('Terminé')],
  ]
  let lx = margin
  for (const [color, label] of items) {
    out.push(`<rect x="${lx}" y="${ly - 10}" width="12" height="12" rx="2" fill="${color}"/>`)
    text(lx + 18, ly, label, `font-size="12" fill="${p.muted}"`)
    lx = Math.round(lx + 26 + label.length * 6.6)
  }

  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" ` +
    `font-family="${escapeXml(p.fontBody)}">${out.join('')}</svg>`
  return { svg, width, height }
}

/** Un texte qui commence comme une formule (`=`, `+`, `-`, `@`, tabulation, retour à la ligne)
 * reçoit une apostrophe, sauf s'il se lit comme un nombre (`-12,5`, `+3 %`) : même règle que
 * `app/core/cells.py` côté serveur (0.5.3, lot 4). */
function safeCell(s: string): string {
  return /^[=+\-@\t\r\n]/.test(s) && !/^[+-]?\d+([.,]\d+)?( ?%)?$/.test(s) ? `'${s}` : s
}

/** CSV lisible par Excel en français : séparateur « ; », guillemets si besoin, marque UTF-8 ;
 * les textes sont protégés des formules avant la mise entre guillemets. */
export function toCsv(rows: (string | number | null | undefined)[][]): string {
  const cell = (v: string | number | null | undefined) => {
    if (v === null || v === undefined) return ''
    const s = typeof v === 'number' ? String(v).replace('.', ',') : safeCell(v)
    return /[";\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
  }
  return '﻿' + rows.map((r) => r.map(cell).join(';')).join('\r\n') + '\r\n'
}

/** Début des noms de fichiers exportés, en anglais pour un écran anglais (0.2.1, L2) */
const STEMS_EN: Record<string, string> = {
  commandes: 'orders',
  planning: 'schedule',
  decisions: 'decisions',
  arbitrage: 'prioritisation',
  scenarios: 'scenarios',
  comite: 'committee',
  dossier: 'file',
  'tableau-de-bord': 'dashboard',
  portefeuille: 'portfolio',
  demandes: 'requests',
  carte: 'map',
  projets: 'projects',
}

/** Le mot d'un nom de fichier dans la langue de l'écran : `fileName(stem('projets'), …)`. */
export const stem = (word: string): string => (lang() === 'en' ? (STEMS_EN[word] ?? word) : word)

/** Nom de fichier sans caractères gênants : « planning-migration-microsoft-365-2026-10-25 ». */
export function fileName(...parts: string[]): string {
  const slugs = parts.map((p) =>
    p
      .normalize('NFD')
      .replace(/[̀-ͯ]/g, '')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-|-$/g, ''),
  )
  // « comite » suivi de « comite-du-numerique » : le mot n'est pas répété (rejeu du 18/11)
  return slugs
    .filter((s, i) => s && !(slugs[i + 1] === s || slugs[i + 1]?.startsWith(`${s}-`)))
    .join('-')
}
