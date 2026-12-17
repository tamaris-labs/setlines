import { describe, expect, it } from 'vitest'

import type { Plan, PlanTask } from '../api'
import { FULL_ACCESS } from './access'
import { escapeXml, fileName, ganttSvg, rowsOf, toCsv, type Palette } from './exports'

const palette: Palette = {
  bg: 'BG',
  surface: 'SURFACE',
  sunken: 'SUNKEN',
  line: 'LINE',
  ink: 'INK',
  muted: 'MUTED',
  accent: 'ACCENT',
  calm: 'CALM',
  swell: 'SWELL',
  rough: 'ROUGH',
  fontBody: 'Inter, sans-serif',
  fontDisplay: 'Newsreader, serif',
}

const t = (id: string, over: Partial<PlanTask> = {}): PlanTask => ({
  id,
  parent_id: null,
  kind: 'task',
  name: id,
  start_date: '2027-01-04',
  end_date: '2027-01-29',
  progress: 0,
  done: false,
  milestone_kind: null,
  due_date: null,
  vendor: false,
  company_id: null,
  sort_order: 0,
  protected: false,
  ...over,
})

const plan = (tasks: PlanTask[]): Plan => ({
  project_id: 'p',
  project_name: 'Migration <M365> & co',
  has_plan: true,
  start_date: '2027-01-04',
  end_date: '2027-06-30',
  progress: 42,
  access: FULL_ACCESS,
  tasks,
  dependencies: [],
  board_columns: [],
  sprints: [],
  teams: [],
  companies: [],
})

describe('export du planning', () => {
  const tasks = [
    t('Recette', { kind: 'milestone', start_date: '2027-06-30', end_date: '2027-06-30', due_date: '2027-06-15', protected: true }),
    t('Cadrage', { kind: 'phase', end_date: '2027-02-26' }),
    t('Audit', { parent_id: 'Cadrage', progress: 100 }),
    t('Choix', { parent_id: 'Cadrage', start_date: '2027-02-01', end_date: '2027-02-26', progress: 50, vendor: true }),
  ]

  it('range les éléments comme le Gantt', () => {
    expect(rowsOf(tasks).map((r) => [r.task.id, r.depth])).toEqual([
      ['Recette', 0],
      ['Cadrage', 0],
      ['Audit', 1],
      ['Choix', 1],
    ])
  })

  it('tient sur une page A4 paysage, avec titre, lignes, mois et légende', () => {
    const page = ganttSvg(plan(tasks), { today: '2027-03-15', palette })
    expect(page.width).toBe(1600)
    expect(page.height).toBe(1131)
    expect(page.svg).toContain('Migration &lt;M365&gt; &amp; co') // échappé
    for (const name of ['Cadrage', 'Audit', 'Choix', 'Recette']) expect(page.svg).toContain(`>${name}<`)
    expect(page.svg).toContain('janv. 27')
    expect(page.svg).toContain('juin 27')
    expect(page.svg).toContain('aujourd’hui') // traduit en anglais depuis la 0.2.1 (L2)
    expect(page.svg).toContain('42 % réalisé')
    // Jalon protégé dont la date prévue dépasse la date due : en rouge
    expect(page.svg).toMatch(/<path d="M[^"]+" fill="ROUGH"\/>/)
    // Prestataire : contour orangé ; tâche finie : remplissage vert
    expect(page.svg).toContain('stroke="SWELL"')
    expect(page.svg).toContain('fill="CALM"')
  })

  it('resserre les lignes quand le planning est long', () => {
    const many = Array.from({ length: 120 }, (_, i) => t(`T${i}`))
    const svg = ganttSvg(plan(many), { today: '2027-01-10', palette }).svg
    const heights = [...svg.matchAll(/<rect x="[\d.]+" y="([\d.]+)" width="1520"/g)].map((m) => Number(m[1]))
    expect(heights.length).toBeGreaterThan(50)
    expect(Math.max(...heights)).toBeLessThan(1131)
  })

  it('met le code devant le nom, et coupe le nom plutôt que le code (1.2.1)', () => {
    const long = 'Recette '.repeat(10).trim()
    const svg = ganttSvg(plan([t('A', { code: 'T-45', name: 'Cadrage' }), t('B', { code: 'T-46', name: long })]), { today: '2027-01-10', palette }).svg
    expect(svg).toContain('>T-45 Cadrage<')
    expect(svg).toContain(`>T-46 ${long.slice(0, 53)}…<`)
  })
})

describe('CSV', () => {
  it('produit un fichier lisible par Excel en français', () => {
    const csv = toCsv([
      ['Nom', 'Budget'],
      ['Toiture; gymnase', 260000.5],
      ['Dit "urgent"', null],
    ])
    expect(csv.startsWith('﻿')).toBe(true)
    expect(csv).toBe('﻿Nom;Budget\r\n"Toiture; gymnase";260000,5\r\n"Dit ""urgent""";\r\n')
  })

  it('protège les textes qui commencent comme une formule (0.5.3, lot 4)', () => {
    const csv = toCsv([['=1+1', '-2+3', '@SUM(A1)', '-12,5', '+3 %', -5, 'Portail']])
    expect(csv).toBe("﻿'=1+1;'-2+3;'@SUM(A1);-12,5;+3 %;-5;Portail\r\n")
    expect(toCsv([['=A1\nB']])).toBe('﻿"\'=A1\nB"\r\n')
  })

  it('donne des noms de fichier propres', () => {
    expect(fileName('planning', 'Rénovation énergétique des écoles', '2026-10-25')).toBe('planning-renovation-energetique-des-ecoles-2026-10-25')
    // Rejeu du 18/11 : « comite-comite-du-numerique » quand le titre commence par « Comité »
    expect(fileName('comite', 'Comité du numérique', '2026-11-28')).toBe('comite-du-numerique-2026-11-28')
    expect(fileName('comite', 'Revue de portefeuille', '2026-11-28')).toBe('comite-revue-de-portefeuille-2026-11-28')
    expect(escapeXml(`a<b>&"'`)).toBe('a&lt;b&gt;&amp;&quot;&apos;')
  })
})
