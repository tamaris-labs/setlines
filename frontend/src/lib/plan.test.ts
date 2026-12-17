import { describe, expect, it } from 'vitest'

import type { PlanView, Project } from '../api'
import { addMonths, approxDate, columns, cycleReviewLabel, cycleStart, reviewSentence, rollingColumns, confidenceDefinition, confidenceLabel, datePosition, planCoverage, planTotals, position, review, sections, shortAmount, span, yearSpans } from './plan'

const TODAY = '2026-10-26'

const project = (over: Partial<Project>): Project =>
  ({
    id: 'p',
    parent_id: null,
    portfolio: null,
    kind: 'project',
    method: 'waterfall',
    status: 'active',
    rank: 1,
    name: 'Projet',
    objective: null,
    manager: null,
    weather: 'calm',
    progress: 0,
    budget_planned: 100_000,
    budget_committed: 0,
    start_date: '2027-01-01',
    end_date: '2027-12-31',
    protected_milestone_at_risk: false,
    visibility: 'open',
    masked: false,
    access: {} as Project['access'],
    type_id: null,
    type_name: null,
    has_plan: false,
    themes: [],
    plan_tier: null,
    children: [],
    ...over,
  }) as Project

describe('échelle du plan', () => {
  const cols = columns('2026-01-01', '2031-12-31', TODAY)

  it('élargit le grain avec l’éloignement', () => {
    expect(cols.filter((c) => c.year === 2026).map((c) => c.label)).toEqual(['T1 2026', 'T2 2026', 'T3 2026', 'T4 2026'])
    expect(cols.filter((c) => c.year === 2027)).toHaveLength(4)
    expect(cols.filter((c) => c.year === 2028).map((c) => c.label)).toEqual(['S1 2028', 'S2 2028'])
    expect(cols.filter((c) => c.year >= 2029).map((c) => c.label)).toEqual(['2029', '2030', '2031'])
    expect(cols.find((c) => c.year === 2028)?.far).toBe(true)
    expect(cols.find((c) => c.year === 2027)?.far).toBe(false)
  })

  it('une année passée tient en une colonne', () => {
    expect(columns('2025-01-01', '2026-12-31', TODAY)[0]).toMatchObject({ label: '2025', past: true })
  })

  it('place les dates colonne par colonne', () => {
    expect(position('2026-01-01', cols)).toBe(0)
    expect(position('2026-04-01', cols)).toBe(1)
    expect(position('2028-07-01', cols)).toBe(9)
    expect(position('2035-01-01', cols)).toBe(cols.length)
    expect(span('2020-01-01', '2021-01-01', cols)).toBeNull()
    expect(span('2027-01-01', '2027-01-02', cols)?.width).toBeGreaterThanOrEqual(0.15)
    expect(yearSpans(cols).find((y) => y.year === 2028)).toMatchObject({ from: 8, to: 10, far: true })
  })

  it('dit une date avec la précision honnête', () => {
    expect(approxDate('2027-08-15', TODAY)).toBe('T3 2027')
    expect(approxDate('2028-08-15', TODAY)).toBe('S2 2028')
    expect(approxDate('2030-02-01', TODAY)).toBe('vers 2030')
    expect(addMonths('2028-11-01', 3)).toBe('2029-02-01')
    expect(shortAmount(1_250_000)).toBe('1,3 M€')
    expect(shortAmount(450_000)).toBe('450 k€')
  })
})

describe('étages et axes', () => {
  const view: PlanView = {
    plan: { name: 'Plan de mandat', start: '2026-01-01', end: '2031-12-31', default: true, sector: 'public' },
    today: TODAY,
    projects: [
      project({ id: 'a', name: 'Pistes', plan_tier: 'flagship', themes: [{ id: 't', name: 'Mobilité', is_primary: true }] }),
      project({ id: 'b', name: 'M365', plan_tier: 'structural' }),
      project({ id: 'c', name: 'Toiture' }),
      project({
        id: 'd',
        name: 'Hors plan, sous-projet phare',
        children: [project({ id: 'e', name: 'École', plan_tier: 'flagship', themes: [{ id: 't2', name: 'Éducation', is_primary: true }] })],
      }),
    ],
    details: {
      a: { confidence: 'committed', budget_by_year: { '2027': 300_000, '2028': 100_000 } },
      b: { confidence: 'planned', budget_by_year: { '2027': 50_000 } },
      c: { confidence: 'planned', budget_by_year: {} },
      d: { confidence: 'planned', budget_by_year: {} },
      e: { confidence: 'planned', budget_by_year: { '2029': 20_000 } },
    },
    preprojects: [
      { id: 'r', number: 4, title: 'Médiathèque', theme: { id: 't3', name: 'Culture' }, portfolio: null, status: 'review', urgency: 'normal', start: '2029-01-01', months: 18, estimate_budget: 2e6, score: 70 },
      { id: 's', number: 5, title: 'Sans date', theme: null, portfolio: null, status: 'submitted', urgency: 'low', start: null, months: null, estimate_budget: null, score: null },
    ],
    can_configure: true,
  }

  it('range par étage puis par axe, et remonte un sous-projet placé', () => {
    const list = sections(view, { groupBy: 'theme', outside: true, preprojects: true })
    expect(list.map((s) => s.key)).toEqual(['flagship', 'structural', 'outside', 'preprojects'])
    expect(list[0].groups.map((g) => g.name)).toEqual(['Éducation', 'Mobilité'])
    expect(list[1].groups[0].name).toBe('Sans axe')
    expect(list[2].groups.flatMap((g) => g.rows.map((r) => r.name))).toEqual(['Toiture'])
    const pre = list[3].groups[0].rows[0]
    expect(pre).toMatchObject({ kind: 'preproject', confidence: 'envisaged', end: '2030-07-01' })
    expect(list[3].groups.flatMap((g) => g.rows)).toHaveLength(1)
  })

  it('totalise le budget par exercice', () => {
    const list = sections(view, { groupBy: 'theme', outside: false, preprojects: false })
    expect(list[0].totals).toEqual({ 2027: 300_000, 2028: 100_000, 2029: 20_000 })
    expect(planTotals(list)).toEqual({ 2027: 350_000, 2028: 100_000, 2029: 20_000 })
  })

  it('laisse les projets en préparation hors des totaux et du cumul d’un programme (0.2.1, C3)', () => {
    const programme = project({
      id: 'g',
      name: 'Autonomie',
      plan_tier: 'structural',
      children: [project({ id: 'h', name: 'Annuaire' }), project({ id: 'i', name: 'Linux', status: 'draft' })],
    })
    const draft = project({ id: 'j', name: 'En préparation', plan_tier: 'structural', status: 'draft' })
    const v = {
      ...view,
      projects: [programme, draft],
      details: {
        g: { confidence: 'planned' as const, budget_by_year: {} },
        h: { confidence: 'planned' as const, budget_by_year: { '2027': 300_000 } },
        i: { confidence: 'planned' as const, budget_by_year: { '2027': 35_000, '2028': 128_000 } },
        j: { confidence: 'planned' as const, budget_by_year: { '2027': 10_000 } },
      },
    }
    const list = sections(v, { groupBy: 'theme', outside: false, preprojects: false })
    const rows = list[0].groups.flatMap((g) => g.rows)
    expect(rows.find((r) => r.id === 'g')?.budget).toEqual({ 2027: 300_000 })
    expect(rows.map((r) => r.id)).toContain('j')
    expect(planTotals(list)).toEqual({ 2027: 300_000 })
  })

  it('sans droit aux montants, aucun total', () => {
    const hidden = { ...view, details: Object.fromEntries(Object.keys(view.details).map((k) => [k, { confidence: 'planned' as const, budget_by_year: null }])) }
    expect(planTotals(sections(hidden, { groupBy: 'theme', outside: false, preprojects: false }))).toBeNull()
  })
})

describe('section « Hors plan » (B16, revue externe B du 15/12)', () => {
  const base = { plan: { name: 'P', start: '2026-01-01', end: '2031-12-31', default: true, sector: 'public' as const }, today: TODAY, preprojects: [], can_configure: true }
  const totalOutside = (view: PlanView) =>
    sections(view, { groupBy: 'theme', outside: true, preprojects: false }).find((s) => s.key === 'outside')
  it('ne double pas un sous-programme sorti du plan', () => {
    // P → S → F, rien de placé ; seul F porte 100 € en 2026
    const view: PlanView = {
      ...base,
      projects: [
        project({ id: 'P', name: 'P', kind: 'program', children: [
          project({ id: 'S', name: 'S', kind: 'program', parent_id: 'P', children: [project({ id: 'F', name: 'F', parent_id: 'S' })] }),
        ] }),
      ],
      details: { P: { confidence: 'planned', budget_by_year: {} }, S: { confidence: 'planned', budget_by_year: {} }, F: { confidence: 'planned', budget_by_year: { '2026': 100 } } },
    }
    const outside = totalOutside(view)!
    expect(outside.groups.flatMap((g) => g.rows.map((r) => r.id))).toEqual(['P'])
    expect(outside.totals).toEqual({ 2026: 100 })
  })

  it('garde seule la branche non placée d’un programme mixte', () => {
    const view: PlanView = {
      ...base,
      projects: [
        project({ id: 'P', name: 'P', kind: 'program', children: [
          project({ id: 'S1', name: 'S1', kind: 'program', parent_id: 'P', children: [project({ id: 'F1', name: 'F1', parent_id: 'S1', plan_tier: 'flagship' })] }),
          project({ id: 'S2', name: 'S2', kind: 'program', parent_id: 'P', children: [project({ id: 'F2', name: 'F2', parent_id: 'S2' })] }),
        ] }),
      ],
      details: {
        P: { confidence: 'planned', budget_by_year: {} }, S1: { confidence: 'planned', budget_by_year: {} }, S2: { confidence: 'planned', budget_by_year: {} },
        F1: { confidence: 'planned', budget_by_year: { '2026': 50 } }, F2: { confidence: 'planned', budget_by_year: { '2026': 100 } },
      },
    }
    const list = sections(view, { groupBy: 'theme', outside: true, preprojects: false })
    expect(list.find((s) => s.key === 'outside')!.groups.flatMap((g) => g.rows.map((r) => r.id))).toEqual(['S2'])
    expect(list.find((s) => s.key === 'outside')!.totals).toEqual({ 2026: 100 })
    expect(planTotals(list)).toEqual({ 2026: 50 })
  })
})

describe('couverture de la ventilation', () => {
  it('distingue le ventilé des enveloppes non ventilées', () => {
    const base = sections(
      {
        plan: { name: 'P', start: '2026-01-01', end: '2031-12-31', default: true, sector: 'public' },
        today: '2026-10-26',
        projects: [
          project({ id: 'a', code: 'P-7', name: 'Pistes', plan_tier: 'flagship', budget_planned: 380_000 }),
          project({ id: 'b', name: 'M365', plan_tier: 'structural', budget_planned: 100_000 }),
        ],
        details: {
          a: { confidence: 'planned', budget_by_year: {} },
          b: { confidence: 'planned', budget_by_year: { '2027': 60_000, '2028': 40_000 } },
        },
        preprojects: [],
        can_configure: true,
      },
      { groupBy: 'theme', outside: false, preprojects: false },
    )
    const c = planCoverage(base, { count: 1, budget_by_year: { '2027': 50_000 }, budget_planned: 50_000 })
    expect(c?.ventilated).toBe(150_000)
    expect(c?.envelope).toBe(530_000)
    expect(c?.missing.map((m) => m.name)).toEqual(['Pistes'])
    // Le code suit la ligne jusqu'à l'écran (1.2.1)
    expect(base[0].groups[0].rows[0].code).toBe('P-7')
    expect(c?.missing[0].code).toBe('P-7')
  })
})

describe('bilan à une date passée (lot CN)', () => {
  const view: PlanView = {
    plan: { name: 'Plan de mandat', start: '2026-01-01', end: '2031-12-31', default: true, sector: 'public' },
    today: TODAY,
    projects: [
      project({ id: 'a', name: 'Pistes', plan_tier: 'flagship', progress: 40, end_date: '2027-12-31', budget_planned: 120_000 }),
      project({ id: 'b', name: 'M365', plan_tier: 'flagship', progress: 80, end_date: '2027-06-30', budget_planned: 100_000 }),
      project({ id: 'c', name: 'Nouveau', plan_tier: 'flagship', progress: 5 }),
    ],
    details: {
      a: { confidence: 'committed', budget_by_year: {}, then: { weather: 'calm', progress: 10, start_date: '2027-01-01', end_date: '2027-11-30', budget_planned: 100_000 } },
      b: { confidence: 'planned', budget_by_year: {}, then: { weather: 'calm', progress: 60, start_date: '2027-01-01', end_date: '2027-06-30', budget_planned: 100_000 } },
      c: { confidence: 'planned', budget_by_year: {}, then: null },
    },
    preprojects: [],
    can_configure: false,
    compare_at: '2026-06-01',
  }

  it('compte glissements, avancement gagné, budget et nouveaux projets', () => {
    const r = review(sections(view, { groupBy: 'theme', outside: false, preprojects: false }))
    expect(r.compared).toBe(2)
    expect(r.added).toBe(1)
    expect(r.slipped).toEqual([{ id: 'a', name: 'Pistes', weeks: 4 }])
    expect(r.progressGain).toBe(25)
    expect(r.budgetDelta).toBe(20_000)
  })

  // Revue externe B du 15/12 (1.1.6)
  const then = (end: string, budget: number | null) => ({ weather: 'calm' as const, progress: 0, start_date: '2027-01-01', end_date: end, budget_planned: budget })

  it('ne compte le budget que sur les feuilles d’un programme (B14)', () => {
    // Programme P et son seul projet F : F passe de 100 000 à 110 000, rien d'autre ne change.
    // La photo d'un programme vaut sa colonne propre (souvent 0), son budget courant est consolidé.
    for (const photo of [0, 100_000]) {
      const v: PlanView = {
        ...view,
        projects: [
          project({
            id: 'P', name: 'Programme', kind: 'program', plan_tier: 'flagship', budget_planned: 110_000,
            children: [project({ id: 'F', name: 'Feuille', parent_id: 'P', budget_planned: 110_000 })],
          }),
        ],
        details: {
          P: { confidence: 'planned', budget_by_year: {}, then: then('2027-12-31', photo) },
          F: { confidence: 'planned', budget_by_year: {}, then: then('2027-12-31', 100_000) },
        },
      }
      const r = review(sections(v, { groupBy: 'theme', outside: false, preprojects: false }))
      expect(r.budgetDelta).toBe(10_000)
      // Même chiffre dans la phrase de l'export PDF
      expect(reviewSentence(r, 'Bilan', '2026-06-01')).toContain(`budget prévu +${shortAmount(10_000)}`)
    }
  })

  it('ne compte comme repoussée qu’une fin reculée de plus de sept jours (B15)', () => {
    const ends: Record<string, string> = { d1: '2027-12-08', d3: '2027-12-10', d4: '2027-12-11', d7: '2027-12-14', d8: '2027-12-15', d31: '2028-01-07' }
    const v: PlanView = {
      ...view,
      projects: Object.entries(ends).map(([id, end]) => project({ id, name: id, plan_tier: 'flagship', end_date: end })),
      details: Object.fromEntries(Object.keys(ends).map((id) => [id, { confidence: 'planned' as const, budget_by_year: {}, then: then('2027-12-07', 100_000) }])),
    }
    const r = review(sections(v, { groupBy: 'theme', outside: false, preprojects: false }))
    expect(r.slipped.map((x) => x.id)).toEqual(['d31', 'd8'])
    // Arrondi à l'affichage seulement : 31 jours font 4 semaines, 8 jours une semaine
    expect(r.slipped.map((x) => x.weeks)).toEqual([4, 1])
    expect(r.meanSlip).toBe(2.8) // (31 + 8) ÷ 2 ÷ 7, au dixième
  })

  it('place une date sur la frise', () => {
    const cols = columns('2026-01-01', '2031-12-31', TODAY)
    expect(datePosition('2025-01-01', cols)).toBeNull()
    const mid = datePosition('2029-01-01', cols)!
    expect(mid).toBeGreaterThan(0.3)
    expect(mid).toBeLessThan(0.9)
  })
})

describe('confiance de planification', () => {
  it('ne reprend pas le vocabulaire financier de l’engagé (audit du 30 octobre)', () => {
    expect(confidenceLabel).toEqual({ committed: 'Acté', planned: 'Planifié', envisaged: 'Envisagé' })
    for (const label of Object.values(confidenceLabel)) expect(label.toLowerCase()).not.toContain('engag')
    expect(Object.keys(confidenceDefinition).sort()).toEqual(['committed', 'envisaged', 'planned'])
  })
})

describe('feuille de route glissante (E5)', () => {
  it('part du trimestre en cours et avance avec la date du jour', () => {
    const cols = rollingColumns('2026-11-24', 18)
    expect(cols).toHaveLength(6)
    expect(cols[0].start).toBe('2026-10-01')
    expect(cols[1].start).toBe('2027-01-01')
    expect(cols[5].end).toBe('2028-04-01')
    expect(rollingColumns('2027-02-01', 12).map((c) => c.key)).toEqual(['2027-T1', '2027-T2', '2027-T3', '2027-T4'])
  })
})

describe('revue de fin de cycle (0.8.2)', () => {
  it('compare à la première photo du cycle, ou à la plus ancienne avant lui', () => {
    const dates = ['2025-12-29', '2026-01-05', '2026-06-01', '2026-11-02']
    expect(cycleStart(dates, '2026-01-01', TODAY)).toBe('2026-01-05')
    expect(cycleStart(dates, '2027-01-01', TODAY)).toBe('2025-12-29')
    expect(cycleStart(['2026-11-02'], '2026-01-01', '2026-10-26')).toBeNull()
  })

  it('porte le nom de son secteur', () => {
    expect(cycleReviewLabel('private')).toBe('Revue de fin de cycle')
    expect(cycleReviewLabel('public')).toBe('Bilan de mi-mandat')
  })

  it('se dit en une phrase pour le PDF, sans montant pour qui ne les voit pas', () => {
    const r = { compared: 12, slipped: [{ id: 'a', name: 'A', weeks: 3 }], meanSlip: 3, added: 2, progressGain: 18, budgetDelta: null }
    expect(reviewSentence(r, 'Revue de fin de cycle', '2026-01-05')).toBe(
      'Revue de fin de cycle depuis le 05/01/2026 : 12 projets suivis, 2 arrivés depuis · avancement moyen +18 pts · 1 fin repoussée (+3 sem.)',
    )
    expect(reviewSentence({ ...r, slipped: [], budgetDelta: 50000 }, 'Bilan', '2026-01-05')).toContain('budget prévu +')
  })
})
