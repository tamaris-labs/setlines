import { describe, expect, it } from 'vitest'

import type { MapData, MapProject } from '../api'
import { arrivalFacts, buildTree, consolidate, contributors, effectiveMeasure, layout, measureOf, pathTo, progressOf, seaSpread, toneOf, walk, weatherOf, type MapNode } from './indicators'

const row = (id: string, over: Partial<MapProject> = {}): MapProject => ({
  id,
  name: id,
  masked: false,
  kind: 'project',
  parent_id: null,
  top_id: id,
  rank: null,
  portfolio_id: 'pf1',
  org_unit_id: 'u1',
  type_id: 't1',
  theme_ids: ['th1'],
  status: 'active',
  weather: 'calm',
  progress: 0,
  budget_planned: 100,
  budget_committed: 0,
  effort_total: 0,
  effort_left: 0,
  delta_weeks: 0,
  protected_risk: false,
  stale_days: 2,
  start_date: null,
  end_date: null,
  has_plan: false,
  ...over,
})

const data = (projects: MapProject[]): MapData => ({
  tenant: 'Ville',
  org_units: [
    { id: 'u1', name: 'Services techniques', parent_id: null },
    { id: 'u2', name: 'Voirie', parent_id: 'u1' },
    { id: 'u3', name: 'Éducation', parent_id: null },
  ],
  portfolios: [
    { id: 'pf1', code: 'PF-1', name: 'Numérique', org_unit_id: 'u1' },
    { id: 'pf2', name: 'Écoles', org_unit_id: 'u3' },
  ],
  themes: [{ id: 'th1', name: 'Transition' }],
  types: [{ id: 't1', name: 'Travaux' }],
  projects,
  today: '2026-10-25',
})

describe('arborescence', () => {
  const projects = [
    row('Programme', { kind: 'program' }),
    row('A', { parent_id: 'Programme', top_id: 'Programme', budget_planned: 300 }),
    row('B', { parent_id: 'Programme', top_id: 'Programme', theme_ids: [] }),
    row('Voie', { org_unit_id: 'u2', code: 'P-9' }),
    row('École', { org_unit_id: 'u3', portfolio_id: 'pf2', type_id: null, theme_ids: [] }),
  ]

  it('range par direction de premier niveau puis portefeuille', () => {
    const tree = buildTree(data(projects), 'org')
    expect(tree.children.map((c) => c.name)).toEqual(['Éducation', 'Services techniques'])
    const st = tree.children[1]
    expect(st.children.map((c) => c.name)).toEqual(['Numérique'])
    expect(st.children[0].children.map((c) => c.name)).toEqual(['Programme', 'Voie']) // Voirie remonte
    expect(st.leaves.map((p) => p.id).sort()).toEqual(['A', 'B', 'Voie']) // le programme n'est pas une feuille
    // Portefeuille et projet gardent leur code (règle des codes courts, 1.2.1)
    expect([st.children[0].code, st.children[0].children[1].code]).toEqual(['PF-1', 'P-9'])
  })

  it('classe un programme selon son projet de tête, sans le couper', () => {
    const tree = buildTree(data(projects), 'theme')
    expect(tree.children.map((c) => c.name)).toEqual(['Transition', 'Non renseigné'])
    const programme = tree.children[0].children.find((c) => c.name === 'Programme')
    expect(programme?.children.map((c) => c.name)).toEqual(['A', 'B'])
  })

  it('lentilles méthode, météo et exercice, et seconde lentille', () => {
    const mixed = [
      row('V1', { method: 'waterfall', weather: 'rough', fiscal_year: 2026 }),
      row('K1', { method: 'kanban', weather: 'calm', fiscal_year: 2027 }),
      row('V2', { method: 'waterfall', weather: 'calm', fiscal_year: 2027 }),
      row('Caché', { masked: true, method: null, weather: null, fiscal_year: null }),
    ]
    const byMethod = buildTree(data(mixed), 'method')
    expect(byMethod.children.map((c) => c.name)).toEqual(['Kanban', 'Par phases', 'Non renseigné'])
    const combined = buildTree(data(mixed), 'method', 'weather')
    const v = combined.children.find((c) => c.name === 'Par phases')!
    expect(v.children.map((c) => c.name)).toEqual(['Calme', 'Grosse mer'])
    expect(v.children[0].children.map((c) => c.name)).toEqual(['V2'])
    expect(v.leaves.map((p) => p.id).sort()).toEqual(['V1', 'V2'])
    const byYear = buildTree(data(mixed), 'year')
    expect(byYear.children.map((c) => c.name)).toEqual(['Portefeuille 2026', 'Portefeuille 2027', 'Non renseigné'])
    // Organisation puis exercice : le portefeuille se subdivise avant les projets
    const org = buildTree(data(mixed), 'org', 'year')
    expect(org.children[0].children[0].children.map((c) => c.name)).toEqual(['Portefeuille 2026', 'Portefeuille 2027', 'Non renseigné'])
  })

  it('imbrique plus de deux lentilles (lot CM)', () => {
    const mixed = [
      row('V1', { method: 'waterfall', weather: 'rough', fiscal_year: 2026 }),
      row('V2', { method: 'waterfall', weather: 'calm', fiscal_year: 2027 }),
      row('V3', { method: 'waterfall', weather: 'calm', fiscal_year: 2026 }),
    ]
    const tree = buildTree(data(mixed), 'method', ['weather', 'year'])
    const calm = tree.children[0].children.find((c) => c.name === 'Calme')
    expect(calm?.children.map((c) => c.name)).toEqual(['Portefeuille 2026', 'Portefeuille 2027'])
    expect(calm?.children[0].children.map((c) => c.name)).toEqual(['V3'])
    // Une lentille répétée ou égale à la première est ignorée
    expect(buildTree(data(mixed), 'method', ['method', 'weather', 'weather']).children[0].children.map((c) => c.name)).toEqual(['Calme', 'Grosse mer'])
  })

  it('suit un chemin et retrouve un projet', () => {
    const tree = buildTree(data(projects), 'org')
    const path = pathTo(tree, 'A')
    expect(path).toEqual(['unit:u1', 'pf:pf1', 'Programme', 'A'])
    expect(walk(tree, path ?? []).map((n) => n.name)).toEqual(['Ville', 'Services techniques', 'Numérique', 'Programme', 'A'])
    expect(walk(tree, ['unit:u1', 'inconnu']).length).toBe(2)
  })
})

describe('consolidation', () => {
  it('applique la règle de météo par part de budget', () => {
    expect(weatherOf([row('a', { weather: 'swell' })]).weather).toBe('swell')
    const big = [row('a', { budget_planned: 800 }), row('b', { weather: 'rough', budget_planned: 200 })]
    expect(weatherOf(big).weather).toBe('swell') // 20 % : houle
    big[1].budget_planned = 300
    expect(weatherOf(big).weather).toBe('rough') // 27 % : grosse mer
  })

  it('pondère l’avancement par la charge et dit les écarts', () => {
    const ind = consolidate([
      row('a', { progress: 100, effort_total: 10, delta_weeks: 6, budget_planned: 100 }),
      row('b', { progress: 0, effort_total: 30, delta_weeks: -2, budget_planned: 300, protected_risk: true }),
      row('c', { progress: 50, effort_total: 0, delta_weeks: null, stale_days: 45, status: 'active' }),
    ])
    expect(ind.progress).toBe(25)
    expect(ind.delayMax).toBe(6)
    expect(ind.delayMean).toBe(1.5) // (100·6 + 300·0) / 400 : l'avance ne compense pas (C14)
    expect(ind.budgetPlanned).toBe(500)
    expect(ind.protectedRisk).toBe(1)
    expect(ind.staleShare).toBeCloseTo(1 / 3)
  })

  it('ne totalise pas un budget dont une part est cachée', () => {
    const ind = consolidate([row('a'), row('b', { budget_planned: null, budget_committed: null })])
    expect(ind.budgetPlanned).toBeNull()
    expect(ind.budgetSeen).toMatchObject({ projects: 1, hidden: 1 })
    expect(contributors('budget', [row('a'), row('b', { budget_planned: null })])).toEqual([])
  })

  it('désigne les projets qui font l’indicateur', () => {
    const leaves = [
      row('calme'),
      row('houle', { weather: 'swell', budget_planned: 500 }),
      row('grosse', { weather: 'rough', budget_planned: 50 }),
      row('retard', { delta_weeks: 3 }),
    ]
    expect(contributors('weather', leaves).map((c) => c.id)).toEqual(['grosse', 'houle'])
    expect(contributors('delay', leaves).map((c) => [c.id, c.value])).toEqual([['retard', '+3 sem.']])
  })
})

describe('disposition', () => {
  const tree = buildTree(
    data([row('gros', { budget_planned: 900, delta_weeks: 5 }), row('petit', { budget_planned: 0 })]),
    'org',
  )
  const pf = tree.children[0].children[0]

  it('donne une surface proportionnelle et garde une place aux zones vides', () => {
    const tiles = layout(pf, 'budget', 400, 200, 0)
    expect(tiles.map((t) => t.node.name)).toEqual(['gros', 'petit'])
    const [big, small] = tiles.map((t) => t.w * t.h)
    expect(big).toBeGreaterThan(small * 20)
    expect(small).toBeGreaterThan(0)
    expect(layout(pf, 'count', 400, 200, 0).map((t) => t.w * t.h)).toEqual([40000, 40000])
  })

  it('compte les projets quand une partie des budgets est cachée', () => {
    const mixed = buildTree(data([row('vu', { budget_planned: 900 }), row('caché', { budget_planned: null })]), 'org')
    const node = mixed.children[0].children[0]
    expect(effectiveMeasure(node, 'budget')).toBe('count')
    expect(layout(node, 'budget', 400, 200, 0).map((t) => t.w * t.h)).toEqual([40000, 40000])
  })

  it('colore par météo ou par écart', () => {
    expect(toneOf(pf.children[0], 'weather')).toBe('calm')
    expect(toneOf(pf.children[0], 'delta')).toBe('rough')
    expect(toneOf(pf.children[1], 'delta')).toBe('calm')
  })
})

describe('projet confidentiel masqué', () => {
  const hidden = row('secret', {
    masked: true,
    name: 'Projet confidentiel',
    weather: null,
    progress: null,
    delta_weeks: null,
    stale_days: null,
    budget_planned: 900,
  })
  const leaves = [row('a', { progress: 50, weather: 'calm' }), hidden]

  it('compte dans le budget, pas dans la météo ni l’avancement', () => {
    const ind = consolidate(leaves)
    expect(ind.budgetPlanned).toBe(1000)
    expect(ind.progress).toBe(50)
    expect(ind.weather).toBe('calm')
    expect(ind.staleShare).toBe(0)
    expect(ind.undisclosed).toBe(false)
  })

  it('ne se montre jamais seul dans les contributeurs', () => {
    expect(contributors('progress', leaves).map((c) => c.id)).toEqual(['a'])
    const budget = contributors('budget', leaves)
    expect(budget.find((c) => c.id === 'secret')).toBeUndefined()
    expect(budget[0]).toMatchObject({ id: 'confidentiels', name: 'Projet confidentiel' })
  })

  it('une tuile faite de projets masqués reste neutre', () => {
    expect(consolidate([hidden]).undisclosed).toBe(true)
    const tree = buildTree(data([hidden]), 'org')
    expect(toneOf(tree, 'weather')).toBe('neutral')
    expect(toneOf(tree, 'risk')).toBe('neutral')
  })
})

describe('mesure de couleur « Risques » (Risques)', () => {
  const tone = (...maxes: (number | null)[]) => toneOf(buildTree(data(maxes.map((m, i) => row(`p${i}`, { risk_max: m }))), 'org'), 'risk')

  it('prend la pire criticité ouverte des projets dont on voit les risques', () => {
    expect(tone(0)).toBe('calm')
    expect(tone(3, 6)).toBe('swell')
    expect(tone(6, 12)).toBe('rough')
    expect(tone(9)).toBe('rough')
    // Un projet aux risques non visibles ne colore pas la zone ; seul, il la laisse neutre
    expect(tone(null, 4)).toBe('swell')
    expect(tone(null)).toBe('neutral')
  })
})

describe('une seule règle de météo consolidée', () => {
  it('suit la part du budget en grosse mer, pas la houle', () => {
    // 60 % en houle, rien en grosse mer : calme selon le cahier des charges (seuils sur la difficulté)
    const leaves = [row('a', { weather: 'swell', budget_planned: 60 }), row('b', { weather: 'calm', budget_planned: 40 })]
    expect(weatherOf(leaves).weather).toBe('calm')
    expect(weatherOf([row('a', { weather: 'rough', budget_planned: 30 }), row('b', { budget_planned: 70 })]).weather).toBe('rough')
    expect(weatherOf([row('a', { weather: 'rough', budget_planned: 15 }), row('b', { budget_planned: 85 })]).weather).toBe('swell')
  })
})

describe('zones de la carte : projets en cours seulement (audit 0.1.18, DSI A3)', () => {
  const tree = buildTree(
    data([
      row('lancé', { budget_planned: 300, weather: 'rough' }),
      row('préparé', { status: 'draft', budget_planned: 200, weather: 'calm' }),
      row('terminé', { status: 'done', budget_planned: 100, weather: 'calm' }),
    ]),
    'org',
  )

  it('compte, mesure et colore comme l’en-tête du portefeuille', () => {
    expect(measureOf(tree, 'count')).toBe(1)
    expect(measureOf(tree, 'budget')).toBe(300)
    expect(toneOf(tree, 'weather')).toBe('rough')
  })
})

describe('Panorama parlant (demande du 17/11)', () => {
  const p = (weather: 'calm' | 'swell' | 'rough' | null, extra: Partial<MapProject> = {}) => ({ weather, status: 'active', protected_risk: false, ...extra }) as unknown as MapProject
  it('répartit une zone en projets lisibles, sans le confidentiel masqué', () => {
    expect(seaSpread([p('calm'), p('rough'), p('rough'), p(null), p('swell', { status: 'draft' } as Partial<MapProject>)])).toEqual({ calm: 1, swell: 0, rough: 2, total: 3 })
  })
  it('compte la grosse mer, les zones touchées et les dates menacées', () => {
    const zone = (leaves: MapProject[]) => ({ leaves }) as unknown as MapNode
    const facts = arrivalFacts([zone([p('rough'), p('calm', { protected_risk: true })]), zone([p('swell')]), zone([p('rough', { protected_risk: true })])])
    expect(facts).toEqual({ rough: 2, zones: 2, protectedRisk: 2 })
  })
})

describe('règle d’un programme au Panorama (0.5.0, lot 5)', () => {
  const leaf = (over: Partial<MapProject>): MapProject => ({ ...({} as MapProject), status: 'active', progress: 0, effort_total: 0, budget_planned: 0, masked: false, ...over })
  it('compte les sous-projets terminés à 100 % et pondère par la charge si chacun en a une', () => {
    expect(progressOf([leaf({ progress: 50, effort_total: 30 }), leaf({ status: 'done', progress: 80, effort_total: 10 })], true)).toBe(63)
    // Un terminé sans charge connue : par le budget, comme le serveur (Vidéoprotection)
    const video = [leaf({ effort_total: 116, budget_planned: 220000 }), leaf({ effort_total: 116, budget_planned: 200000 }), leaf({ status: 'done', progress: 100, budget_planned: 45000 })]
    expect(progressOf(video, true)).toBe(10)
  })
})
