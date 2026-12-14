import { describe, expect, it } from 'vitest'

import type { Support } from '../api'
import type { Palette } from './exports'
import { decisionRows, slideSvg, supportSlides, wrap } from './instances'

const support = (over: Partial<Support> = {}): Support => ({
  generated_at: '2027-02-10T09:00:00Z',
  project: {
    id: 'p',
    name: 'Migration Microsoft 365',
    manager: 'Julie Bernard',
    status: 'active',
    objective: null,
    weather: 'swell',
    weather_comment: 'Formation en retard',
    weather_at: '2027-02-01',
    progress: 72,
    start_date: '2027-01-04',
    end_date: '2027-06-28',
  },
  budget: { planned: 510000, committed: 255000 },
  milestones: [
    { name: 'Recette', planned: '2027-05-24', due: '2027-05-15', protected: true, late: true, done: false },
    { name: 'Lancement', planned: '2027-01-04', due: '2027-01-04', protected: false, late: false, done: true },
  ],
  risks: [{ label: 'Adhésion des agents', severity: 'high', action: 'Former les référents', due_date: null }],
  children: [],
  decisions_expected: ['Date de bascule'],
  actions: [{ text: 'Planifier la formation', owner: 'Julie Bernard', due_date: '2027-02-01', late: true }],
  decisions: [{ text: 'Généralisation en trois vagues', decided_on: '2027-01-20' }],
  ...over,
})

const meta = { title: 'Copil · M365', project: 'Migration Microsoft 365', scheduledAt: '2027-02-15T14:00:00', location: 'Salle du conseil', frozenAt: null }

describe('support de séance', () => {
  it('suit l’ordre d’un comité et marque ce qui inquiète', () => {
    const slides = supportSlides(support(), meta)
    expect(slides.map((s) => s.title)).toEqual(['Copil · M365', 'Météo et avancement', 'Jalons', 'Risques ouverts', 'Actions en cours', 'Décisions'])
    const weather = slides[1]
    expect(weather.lead?.map((l) => l.value)).toEqual(['Houle', '72 %', '510 k€'])
    expect(weather.lead?.[2].label).toBe('Budget · 50 % engagé')
    const jalons = slides[2].lines
    expect(jalons[0]).toMatchObject({ tone: 'rough', text: 'Recette (date protégée)' })
    expect(jalons[1]).toMatchObject({ tone: 'calm', aside: 'atteint' })
    expect(slides[5].lines[0]).toMatchObject({ text: 'À décider : Date de bascule', tone: 'swell' })
  })

  it('n’affiche ni montants ni risques à qui ne les voit pas', () => {
    const slides = supportSlides(support({ budget: null, risks: null }), { ...meta, frozenAt: '2027-02-15T15:00:00Z' })
    expect(slides.map((s) => s.title)).not.toContain('Risques ouverts')
    expect(slides[1].lead?.map((l) => l.label)).toEqual(['Météo', 'Avancement'])
    expect(slides[0].lines[2].text).toBe('Support figé le 15 févr. 2027')
  })

  it('met les risques critiques à part (support enrichi, rc.10) ; un ancien support figé sans criticité n’en a pas', () => {
    const risks = [
      { label: 'Recours', severity: 'high', action: null, due_date: null, criticality: 16, zone: 'critical' as const, state: 'occurred' as const },
      { label: 'Licences', severity: 'medium', action: null, due_date: null, criticality: 6, zone: 'moderate' as const, state: 'identified' as const },
    ]
    const slides = supportSlides(support({ risks }), meta)
    const titles = slides.map((s) => s.title)
    expect(titles.indexOf('Risques critiques')).toBe(titles.indexOf('Risques ouverts') - 1)
    const critical = slides.find((s) => s.title === 'Risques critiques')
    expect(critical?.lines).toEqual([{ text: 'Recours', aside: 'criticité 16 · survenu', tone: 'rough' }])
    expect(supportSlides(support(), meta).map((s) => s.title)).not.toContain('Risques critiques')
  })

  it('découpe les longues listes', () => {
    const many = Array.from({ length: 11 }, (_, i) => ({ text: `Action ${i}`, owner: null, due_date: null, late: false }))
    const titles = supportSlides(support({ actions: many }), meta).map((s) => s.title)
    expect(titles).toContain('Actions en cours (suite)')
  })

  it('dessine une diapositive 16:9 lisible', () => {
    const p = { bg: 'BG', surface: 'S', sunken: 'K', line: 'L', ink: 'INK', muted: 'MUTED', accent: 'A', calm: 'CALM', swell: 'SWELL', rough: 'ROUGH', fontBody: 'Inter', fontDisplay: 'Serif' } as Palette
    const slide = supportSlides(support(), meta)[2]
    const page = slideSvg(slide, p, 3, 6, 'Copil · M365')
    expect([page.width, page.height]).toEqual([1600, 900])
    expect(page.svg).toContain('>Jalons<')
    expect(page.svg).toContain('>3 / 6<')
    expect(page.svg).toContain('fill="ROUGH"')
  })

  it('coupe les textes sans couper les mots', () => {
    expect(wrap('un deux trois quatre', 9)).toEqual(['un deux', 'trois', 'quatre'])
  })

  it('exporte le registre', () => {
    const rows = decisionRows([
      { id: '1', code: 'DC-3', project_id: 'p', meeting_id: null, meeting: null, text: 'A', decided_on: '2027-01-01', replaces_id: null, replaced: true, author: 'Julie' },
    ] as never)
    expect(rows[0][0]).toBe('Code')
    expect(rows[1]).toEqual(['DC-3', '2027-01-01', 'A', 'Hors instance', 'Remplacée', 'Julie'])
  })
})
