/**
 * Exports du plan pluriannuel : PDF (pages 16:9) au socle ; PowerPoint (formes et textes
 * modifiables) de la version Pro (`src/pro/planPptx.ts`, 0.6.0), branché par le registre.
 * Les deux partent des mêmes lignes, déjà filtrées par les droits côté serveur.
 */
import { api, type PlanView } from '../api'
import { download, pagesToPdf, printPalette } from './download'
import { escapeXml, fileName, type Palette } from './exports'
import { coded } from './codes'
import { approxDate, confidenceLabel, cycleReviewLabel, cycleStart, review, reviewSentence, sectionLabel, shortAmount, span, yearSpans, type Column, type PlanRow, type Section } from './plan'
import { tr } from './i18n'
import { pro } from './extensions'

export interface Line {
  kind: 'section' | 'group' | 'row' | 'total'
  label: string
  note?: string
  row?: PlanRow
  budget?: Record<number, number> | null
}

const PER_PAGE = 16

/** Lignes à dessiner, page par page ; chaque page reprend l'en-tête des années. */
export function pages(list: Section[], totals: Record<number, number> | null, sector: 'public' | 'private', today: string): Line[][] {
  const lines: Line[] = []
  if (totals) lines.push({ kind: 'total', label: tr('Total du plan'), budget: totals })
  for (const s of list) {
    lines.push({ kind: 'section', label: sectionLabel(s.key, sector), budget: s.totals })
    for (const g of s.groups) {
      lines.push({ kind: 'group', label: g.name })
      for (const r of g.rows) {
        const when = r.start && r.end ? `${approxDate(r.start, today)} → ${approxDate(r.end, today)}` : tr('dates à fixer')
        lines.push({ kind: 'row', label: coded(r), note: `${when} · ${confidenceLabel[r.confidence]}`, row: r, budget: r.budget })
      }
    }
  }
  const out: Line[][] = []
  for (let i = 0; i < lines.length; i += PER_PAGE) out.push(lines.slice(i, i + PER_PAGE))
  return out.length ? out : [[]]
}

const W = 1600
const H = 900
const LEFT = 360
const TOP = 150
const LINE = 44

function pageSvg(lines: Line[], cols: Column[], view: PlanView, p: Palette, page: number, count: number, bilan: string | null = null): string {
  const x = (u: number) => LEFT + (u / cols.length) * (W - LEFT - 40)
  const t = (s: string, n: number) => escapeXml(s.length > n ? `${s.slice(0, n - 1)}…` : s)
  const out: string[] = [
    `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" font-family="${escapeXml(p.fontBody)}">`,
    `<defs><pattern id="hatch" width="8" height="8" patternTransform="rotate(45)" patternUnits="userSpaceOnUse"><rect width="4" height="8" fill="${p.muted}"/></pattern></defs>`,
    `<rect width="${W}" height="${H}" fill="${p.bg}"/>`,
    `<text x="40" y="56" font-size="34" font-family="${escapeXml(p.fontDisplay)}" fill="${p.ink}">${t(view.plan.name, 70)}</text>`,
    `<text x="40" y="88" font-size="17" fill="${p.muted}">Au ${escapeXml(view.today)} · confiance de planification : plein = acté, estompé = planifié, hachuré = envisagé · ≈ : années indicatives · page ${page}/${count}</text>`,
  ]
  // Bilan, revue de fin de cycle ou bilan de mi-mandat (0.8.2) : la comparaison en une phrase
  if (bilan) out.push(`<text x="40" y="110" font-size="15" font-weight="700" fill="${p.ink}">${t(bilan, 170)}</text>`)
  cols.forEach((c, i) => {
    if (c.far) out.push(`<rect x="${x(i)}" y="${TOP - 40}" width="${x(i + 1) - x(i)}" height="${H - TOP}" fill="${p.sunken}" opacity="0.5"/>`)
    out.push(`<line x1="${x(i)}" y1="${TOP - 40}" x2="${x(i)}" y2="${H - 30}" stroke="${p.line}"/>`)
    if (c.grain !== 'year') out.push(`<text x="${x(i) + 4}" y="${TOP - 10}" font-size="13" fill="${p.muted}">${c.label.split(' ')[0]}</text>`)
  })
  for (const y of yearSpans(cols))
    out.push(`<text x="${x(y.from) + 4}" y="${TOP - 24}" font-size="16" font-weight="700" fill="${p.ink}">${y.far ? '≈ ' : ''}${y.year}</text>`)
  lines.forEach((l, i) => {
    const y = TOP + i * LINE
    if (l.kind === 'section' || l.kind === 'total')
      out.push(`<text x="40" y="${y + 26}" font-size="20" font-weight="700" fill="${p.ink}">${t(l.label, 30)}</text>`)
    else if (l.kind === 'group') out.push(`<text x="40" y="${y + 28}" font-size="14" font-weight="700" fill="${p.muted}">${t(l.label.toUpperCase(), 40)}</text>`)
    else if (l.row) {
      const r = l.row
      out.push(`<text x="40" y="${y + 18}" font-size="16" fill="${p.ink}">${t(l.label, 36)}</text>`)
      out.push(`<text x="40" y="${y + 36}" font-size="12" fill="${p.muted}">${t(l.note ?? '', 52)}</text>`)
      const bar = r.start && r.end ? span(r.start, r.end, cols) : null
      if (bar) {
        const color = r.weather ? p[r.weather] : p.accent
        const fill = r.confidence === 'envisaged' ? 'url(#hatch)' : color
        const opacity = r.confidence === 'planned' ? 0.65 : 1
        out.push(
          `<rect x="${x(bar.from)}" y="${y + 8}" width="${Math.max(x(bar.from + bar.width) - x(bar.from), 6)}" height="12" rx="6" fill="${fill}" opacity="${opacity}"${r.confidence === 'envisaged' ? ` stroke="${color}" stroke-dasharray="4 3"` : ''}/>`,
        )
      }
    }
    if (l.budget)
      for (const ys of yearSpans(cols))
        if (l.budget[ys.year] !== undefined)
          out.push(
            `<text x="${(x(ys.from) + x(ys.to)) / 2}" y="${y + (l.kind === 'row' ? 36 : 26)}" font-size="12" text-anchor="middle" fill="${p.muted}">${escapeXml(shortAmount(l.budget[ys.year]))}</text>`,
          )
  })
  out.push('</svg>')
  return out.join('')
}

export async function exportPlan(
  format: 'pdf' | 'pptx',
  data: { view: PlanView; cols: Column[]; list: Section[]; totals: Record<number, number> | null },
): Promise<void> {
  // Le serveur autorise et trace l'export avant que le fichier soit produit
  await api.recordExport(format === 'pdf' ? 'plan-pdf' : 'plan-pptx')
  const palette = printPalette()
  const all = pages(data.list, data.totals, data.view.plan.sector, data.view.today)
  const name = fileName(data.view.plan.name, data.view.today)
  const since = data.view.compare_at
  const cycle = since && since === cycleStart(data.view.compare_dates ?? [], data.view.plan.start, data.view.today)
  const bilan = since ? reviewSentence(review(data.list), cycle ? cycleReviewLabel(data.view.plan.sector) : tr('Bilan'), since) : null
  if (format === 'pdf') {
    const svgs = all.map((lines, i) => ({ svg: pageSvg(lines, data.cols, data.view, palette, i + 1, all.length, bilan), width: W, height: H }))
    download(await pagesToPdf(svgs, data.view.plan.name), `${name}.pdf`)
  } else if (pro.planToPptx) download(await pro.planToPptx(all, data.cols, data.view, palette), `${name}.pptx`)
}
