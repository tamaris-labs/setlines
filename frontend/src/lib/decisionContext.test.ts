import { describe, expect, it } from 'vitest'

import {
  conflictsTouching,
  dashboardWorkshop,
  originLabel,
  contextText,
  decodeContext,
  encodeContext,
  filterLabel,
  originHref,
  peakHref,
  projectsAtRisk,
  scopeSentence,
  teamMonthConflicts,
  workshopHref,
  type DecisionContext,
} from './decisionContext'

const A = '3f2a6c1e-0b4d-4e8a-9c71-2d5e8f9a0b1c'
const B = '9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d'
const UNIT = 'unit:11111111-2222-4333-8444-555555555555'
const PF = 'pf:66666666-7777-4888-9999-000000000000'

const spot: DecisionContext = {
  from: 'spot',
  indicator: 'protected',
  lens: 'org',
  then: [],
  path: [UNIT, PF],
  observed: '2026-10-30',
  ids: [A, B],
}

describe('contexte de décision (A02)', () => {
  it('fait l’aller-retour Spot → atelier sans perte', () => {
    const query = encodeContext(spot)
    expect(query).toBe(`depuis=spot&ind=protected&l=org&p=${UNIT},${PF}&obs=2026-10-30&ids=${A},${B}`)
    expect(decodeContext(query)).toEqual(spot)
    expect(decodeContext(`?${query}`)).toEqual(spot)
    expect(workshopHref(spot)).toBe(`#/atelier?${query}`)
    expect(peakHref(spot)).toBe(`#/peak?${query}`)
  })

  it('ne porte ni nom ni montant : des identifiants seulement', () => {
    const query = encodeContext({ ...spot, ids: [A, 'Toiture du gymnase', '120 000 €'] })
    expect(query).not.toMatch(/Toiture|€|gymnase/)
    expect(decodeContext(query)?.ids).toEqual([A])
  })

  it('un lien direct sans origine n’a pas de contexte', () => {
    expect(decodeContext('')).toBeNull()
    expect(decodeContext('ids=' + A)).toBeNull()
    expect(decodeContext('depuis=ailleurs&ids=' + A)).toBeNull()
    expect(workshopHref(null)).toBe('#/atelier')
    expect(peakHref(null)).toBe('#/peak')
  })

  it('ignore proprement un contexte invalide', () => {
    const c = decodeContext(
      `depuis=tableau&ind=inconnu&l=planete&p=${UNIT}&obs=2026-02-31&ids=pas-un-id,${A},${A},<script>`,
    )
    expect(c).toEqual({ from: 'tableau', indicator: null, lens: null, then: [], path: [], observed: null, ids: [A] })
    const odd = decodeContext(`depuis=spot&l=org&e=org,theme,inconnu&p=${UNIT},javascript:alert(1),../x`)
    expect(odd?.then).toEqual(['theme'])
    expect(odd?.path).toEqual([UNIT])
  })

  it('borne le nombre de projets transmis', () => {
    const many = Array.from({ length: 80 }, (_, i) => `00000000-0000-4000-8000-${String(i).padStart(12, '0')}`)
    expect(decodeContext(encodeContext({ ...spot, ids: many }))?.ids).toHaveLength(50)
  })

  it('retourne à Spot sur la même lentille, le même niveau et le même indicateur', () => {
    expect(originHref(spot)).toBe(`#/carte?l=org&p=${UNIT},${PF}&i=protected`)
    expect(originHref({ ...spot, from: 'tableau' })).toBe('#/tableau-de-bord')
    expect(originHref({ ...spot, lens: null, path: [], indicator: null })).toBe('#/carte')
  })

  it('distingue les unités : projets du signal, mois d’équipe en surcharge', () => {
    expect(projectsAtRisk(2)).toBe('2 projets à dates protégées menacées')
    expect(projectsAtRisk(1)).toBe('1 projet à date protégée menacée')
    expect(teamMonthConflicts(4)).toBe('4 mois d’équipe en surcharge')
    expect(teamMonthConflicts(0)).toBe('aucun mois d’équipe en surcharge')
  })

  it('rapproche les conflits des projets du signal par identifiant', () => {
    const conflicts = [
      { project_ids: [A, null] },
      { project_ids: [null, 'autre'] },
      { project_ids: [B] },
      {},
    ]
    expect(conflictsTouching(conflicts, [A, B])).toBe(2)
    expect(conflictsTouching(conflicts, [])).toBe(0)
  })

  it('annonce et explique l’élargissement au portefeuille', () => {
    const s = scopeSentence('Organisation › Services techniques', 4, 3)
    expect(s).toContain('Portée élargie au portefeuille entier')
    expect(s).toContain('toutes les équipes partagées')
    expect(s).toContain('3 conflits sur 4 touchent les projets du signal')
    expect(scopeSentence(null, 4, 0)).toContain('Aucun des 4 conflits')
  })

  it('écrit le contexte d’une demande d’arbitrage sans nom de projet ni montant', () => {
    const scope = filterLabel(spot, ['Services techniques'])
    expect(scope).toBe('Organisation › Services techniques')
    const text = contextText(spot, { scope, signal: 2, conflicts: 4, observedLabel: '30 oct. 2026' })
    expect(text).toBe(
      'Contexte : Panorama, Organisation › Services techniques, 2 projets à dates protégées menacées, observé le 30 oct. 2026. L’atelier compare 4 mois d’équipe en surcharge au plan validé, calculés sur toutes les équipes partagées.',
    )
    expect(text).not.toMatch(/€|Toiture|Groupe scolaire/)
  })
})

describe('atelier ouvert depuis le tableau de bord (rejeu du 18/11)', () => {
  it('garde le tableau de bord pour origine', () => {
    const href = workshopHref(dashboardWorkshop([A], '2026-11-18'))
    expect(href).toBe(`#/atelier?depuis=tableau&ind=protected&obs=2026-11-18&ids=${A}`)
    const back = decodeContext(href.split('?')[1])!
    expect(originLabel[back.from]).toBe('Tableau de bord')
    expect(originHref(back)).toBe('#/tableau-de-bord')
  })
})
