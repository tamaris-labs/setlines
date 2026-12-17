import { describe, expect, it } from 'vitest'

import type { Milestone, ProjectAttention, ProjectDetail, Risk } from '../api'
import { FULL_ACCESS } from './access'
import { milestoneDelay, quietSentence, toHandle } from './attention'

const milestone = (over: Partial<Milestone> = {}): Milestone => ({
  id: 'm1',
  name: 'Recette',
  due_date: '2026-10-24',
  planned_date: '2026-10-24',
  kind: 'internal',
  done: false,
  protected: false,
  late: false,
  overdue: false,
  ...over,
})

const attention = (over: Partial<ProjectAttention> = {}): ProjectAttention => ({
  today: '2026-10-30',
  checked: ['risks', 'milestones', 'actions', 'arbitrations'],
  overdue_actions: [],
  pending_arbitrations: [],
  ...over,
})

const project = (over: Partial<ProjectDetail> = {}): ProjectDetail =>
  ({
    id: 'p1',
    parent_id: null,
    portfolio: null,
    kind: 'project',
    method: 'waterfall',
    status: 'active',
    rank: 1,
    name: 'Migration Microsoft 365',
    objective: null,
    manager: null,
    weather: 'calm',
    progress: 74,
    budget_planned: null,
    budget_committed: null,
    start_date: '2026-06-01',
    end_date: '2026-11-28',
    protected_milestone_at_risk: false,
    type_id: null,
    type_name: null,
    has_plan: true,
    visibility: 'open',
    masked: false,
    access: FULL_ACCESS,
    themes: [],
    children: [],
    breadcrumb: [],
    milestones: [],
    risks: [],
    weather_history: [{ id: 'w1', weather: 'calm', comment: null, author: null, created_at: '2026-10-30T04:01:00Z' }],
    attention: attention(),
    ...over,
  }) as ProjectDetail

describe('« À traiter » de la synthèse (audit A03)', () => {
  it('reprend, sur la fiche d’un programme, ce qui attend dans ses projets (0.1.18)', () => {
    const child = {
      id: 'c1',
      code: 'P-7',
      name: 'Messagerie et agendas',
      status: 'active' as const,
      can_see_risks: true,
      milestones: [],
      risks: [],
      last_news: '2026-10-29T04:01:00Z',
      attention: attention({ pending_arbitrations: [{ id: 'q1', code: 'AR-2', question: 'Prolonger le prestataire ?', recipient: 'Sophie Garnier', due_date: '2026-10-27', late: true }] }),
    }
    const quiet = { ...child, id: 'c2', name: 'Suite bureautique', attention: attention() }
    const p = project({ children: [{ id: 'c1' }, { id: 'c2' }] as never, children_attention: [quiet, child] })
    const items = toHandle(p, '2026-10-30')
    expect(items).toHaveLength(1)
    expect(items[0].what).toBe('Arbitrage en retard')
    // Le destinataire reste en tête (bouton « Décider »), le projet est nommé, la ligne ouvre sa fiche
    expect(items[0].meta).toEqual(['Sophie Garnier'])
    expect(items[0].project).toEqual({ code: 'P-7', name: 'Messagerie et agendas' })
    expect(items[0].code).toBe('AR-2')
    expect(items[0].href).toMatch(/^#\/projets\/c1\?onglet=arbitrages/)
    expect(items[0].late).toBe(true)
    // Rien n'attend : la phrase dit que les projets ont été regardés
    expect(quietSentence(project({ children: [{ id: 'c1' }, { id: 'c2' }] as never, children_attention: [quiet, { ...quiet, id: 'c3' }] }))).toContain('dans les 2 projets en cours du programme')
  })

  it('montre une action échue et ouvre Gouvernance › Actions', () => {
    const p = project({
      attention: attention({ overdue_actions: [{ id: 'a1', code: 'A-5', text: 'Planifier les sessions de formation', owner: 'Julie Bernard', due_date: '2026-10-26', meeting_id: null }] }),
    })
    const [item] = toHandle(p, '2026-10-30')
    expect(item.what).toBe('Action échue')
    expect(item.detail).toContain('échue le 26 oct.')
    expect(item.href).toMatch(/^#\/projets\/p1\?onglet=instances&action=/)
    expect(item.link).toBe('Gouvernance › Actions')
    expect(item.code).toBe('A-5')
  })

  it('montre un jalon non atteint à date passée et ouvre la tâche dans le planning', () => {
    const p = project({ milestones: [milestone({ overdue: true, code: 'T-4' })] })
    const [item] = toHandle(p, '2026-10-30')
    expect(item.what).toBe('Jalon non atteint, date passée')
    // Le code du jalon cité passe à la ligne (règle des codes courts, 1.2.1)
    expect(item.code).toBe('T-4')
    expect(item.href).toBe('#/projets/p1/planning?tache=m1')
  })

  it('distingue la date protégée menacée du jalon passé', () => {
    const threatened = milestone({ protected: true, late: true, due_date: '2026-11-15', planned_date: '2026-11-28' })
    expect(milestoneDelay(threatened)?.what).toBe('Date protégée menacée')
    expect(milestoneDelay(threatened)?.detail).toContain('après sa date due du 15 nov. 2026')
    expect(milestoneDelay({ ...threatened, done: true })).toBeNull()
    expect(milestoneDelay(milestone())).toBeNull()
  })

  it('compte les arbitrages en attente, en retard ou non', () => {
    const p = project({
      attention: attention({ pending_arbitrations: [{ id: 'q1', question: 'Décaler ?', recipient: 'Sophie Garnier', due_date: '2026-10-29', late: true }] }),
    })
    const [item] = toHandle(p, '2026-10-30')
    expect(item.what).toBe('Arbitrage en retard')
    expect(item.href).toMatch(/^#\/projets\/p1\?onglet=arbitrages&arbitrage=/)
  })

  it('dit ce qui a été vérifié quand rien n’attend', () => {
    expect(toHandle(project(), '2026-10-30')).toEqual([])
    expect(quietSentence(project())).toBe(
      'Vérifié au 30 oct. 2026 : aucune action échue, aucun arbitrage en attente, aucun jalon en retard, aucun risque critique ni action de risque échue.',
    )
  })

  it('ne parle pas de ce qui n’a pas été vérifié pour la personne', () => {
    const reader = project({ access: { ...FULL_ACCESS, can_see_risks: false }, attention: attention({ checked: ['milestones', 'actions', 'arbitrations'] }) })
    expect(quietSentence(reader)).not.toContain('risque')
    const old = project({ attention: undefined, access: { ...FULL_ACCESS, can_see_risks: false } })
    expect(quietSentence(old)).toBe('Vérifié : aucun jalon en retard.')
  })

  it('montre les risques critiques ouverts et ceux dont l’action est échue (Risques)', () => {
    const risk = (over: Partial<Risk>): Risk => ({
      id: 'r', label: 'Risque', severity: 'medium', action: null, due_date: null, closed: false,
      probability: 3, impact: 2, criticality: 6, zone: 'moderate', residual_probability: null,
      residual_impact: null, residual_criticality: null, residual_zone: null, owner: null,
      category: null, strategy: null, state: 'identified', ...over,
    })
    const p = project({
      risks: [
        risk({ id: 'c', code: 'R-3', label: 'Recours', probability: 3, impact: 4, criticality: 12, zone: 'critical', severity: 'high', owner: { id: 'u', name: 'Julie Bernard' } }),
        risk({ id: 'f', label: 'Forte, sans échéance', probability: 3, impact: 3, criticality: 9, zone: 'high', severity: 'high' }),
        risk({ id: 'o', label: 'Livraison', due_date: '2026-10-20' }),
        risk({ id: 'x', label: 'Clos', criticality: 16, zone: 'critical', closed: true }),
      ],
    })
    const items = toHandle(p, '2026-10-30')
    expect(items.map((i) => i.what)).toEqual(['Risque critique', 'Action de risque échue'])
    expect(items[0].detail).toBe('Recours · criticité 12 · Julie Bernard')
    expect(items[0].code).toBe('R-3')
    expect(items[1].detail).toContain('action échue le 20 oct.')
    expect(items[0].link).toBe('Gouvernance › Risques')
    // Sans droit sur les risques : rien
    expect(toHandle({ ...p, access: { ...FULL_ACCESS, can_see_risks: false } }, '2026-10-30')).toEqual([])
  })

  it('calcule « sans nouvelles » à la date de l’organisation, pas du navigateur', () => {
    const p = project({ weather_history: [{ id: 'w1', weather: 'calm', comment: null, author: null, created_at: '2026-09-01T10:00:00Z' }] })
    expect(toHandle(p, '2026-09-02').map((i) => i.key)).toContain('news')
  })
  it('compte le lancement comme des nouvelles, et rien pour un programme (audits 0.1.11)', () => {
    const launched = project({ weather_history: [], launched_at: '2026-10-29T09:00:00Z' })
    expect(toHandle(launched, '2026-10-30').map((i) => i.key)).not.toContain('news')
    const programme = project({ weather_history: [], children: [project()] as unknown as ProjectDetail['children'] })
    expect(toHandle(programme, '2026-10-30').map((i) => i.key)).not.toContain('news')
  })
})

describe('« Sans nouvelles » à 7 jours (choix du 24/11)', () => {
  const at = (created_at: string) => project({ weather_history: [{ id: 'w', weather: 'calm', comment: null, author: null, created_at }] })
  it('signale une semaine sans météo, pas six jours', () => {
    expect(toHandle(at('2026-10-23T09:00:00Z'), '2026-10-30').map((i) => i.what)).toEqual(['Sans nouvelles'])
    expect(toHandle(at('2026-10-24T09:00:00Z'), '2026-10-30')).toEqual([])
  })
})
