import { describe, expect, it } from 'vitest'

import type { Benefit, BenefitsSummary } from '../api'
import {
  benefitState,
  draftOf,
  expectedText,
  inputOf,
  outcomeText,
  outcomeWritten,
  parseNumber,
  resultDraftOf,
  resultPatchOf,
  summarySentence,
  valueText,
} from './benefits'

const benefit = (over: Partial<Benefit> = {}): Benefit => ({
  id: 'b',
  label: 'Coût des liaisons louées',
  indicator: 'Abonnements opérateurs',
  unit: '€/an',
  baseline: 18000,
  target: 6000,
  target_date: '2027-04-30',
  actual: null,
  measured_on: null,
  comment: null,
  reached: null,
  amounts_hidden: false,
  request_id: null,
  project_id: 'p',
  ...over,
})

const nbsp = (s: string) => s.replace(/[  ]/g, ' ')

describe('bénéfices attendus', () => {
  it('écrit une valeur avec son unité', () => {
    expect(valueText(98, '%')).toBe('98 %')
    expect(nbsp(valueText(6000, '€/an'))).toBe('6 000 €/an')
    expect(valueText(null, '%')).toBe('—')
    expect(valueText(99.4, null)).toBe('99,4')
  })

  it('dit le chemin du départ à la cible, sans montant pour qui ne les voit pas', () => {
    expect(nbsp(expectedText(benefit()))).toBe('18 000 → 6 000 €/an')
    expect(expectedText(benefit({ baseline: null, target: 80, unit: '%' }))).toBe('Cible 80 %')
    expect(expectedText(benefit({ target: null, baseline: null }))).toBe('Cible à fixer')
    expect(expectedText(benefit({ amounts_hidden: true, baseline: null, target: null }))).toMatch(/réservé/)
  })

  it('classe un bénéfice : atteint, pas atteint, à mesurer, mesuré sans cible', () => {
    expect(benefitState(benefit({ reached: true, actual: 5000 }))).toBe('reached')
    expect(benefitState(benefit({ reached: false, actual: 7200 }))).toBe('missed')
    expect(benefitState(benefit())).toBe('pending')
    expect(benefitState(benefit({ target: null, actual: 3 }))).toBe('unknown')
  })

  it('lit les nombres à la française et refuse le reste', () => {
    expect(parseNumber('6 000,5')).toBe(6000.5)
    expect(parseNumber('')).toBeNull()
    expect(parseNumber('beaucoup')).toBeUndefined()
  })

  it('fait l’aller-retour entre une ligne et son brouillon', () => {
    const draft = draftOf(benefit({ baseline: 92.5 }))
    expect(draft.baseline).toBe('92,5')
    expect(inputOf(draft)).toEqual({
      label: 'Coût des liaisons louées',
      indicator: 'Abonnements opérateurs',
      unit: '€/an',
      baseline: 92.5,
      target: 6000,
      target_date: '2027-04-30',
      nature: null,
      annual_value: null,
      value_years: null,
    })
    expect(inputOf({ ...draft, label: 'x' })).toBeNull()
    expect(inputOf({ ...draft, target: 'six' })).toBeNull()
    // Valeurs masquées : on n'envoie pas de montant qu'on ne voit pas
    expect(inputOf(draft, false)).not.toHaveProperty('target')
  })

  it('résume les projets clos en une phrase', () => {
    const s: BenefitsSummary = {
      closed: 1,
      with_benefits: 1,
      measured_projects: 1,
      benefits: 3,
      benefits_measured: 2,
      benefits_reached: 1,
      to_measure: [],
    }
    expect(summarySentence(s)).toBe('1 projet clos : 1 sur 1 avec des bénéfices mesurés · 1 bénéfice atteint sur 2 mesurés.')
    expect(summarySentence({ ...s, closed: 0 })).toMatch(/Aucun projet clos/)
    expect(summarySentence({ ...s, closed: 2, with_benefits: 0 })).toBe('2 projets clos, sans bénéfice attendu déclaré.')
  })

  it('n’envoie du résultat que ce qui change, jamais un montant masqué', () => {
    const b = benefit({ actual: 7200, measured_on: '2026-10-01' })
    const d = resultDraftOf(b)
    expect(d).toEqual({ actual: '7200', measured_on: '2026-10-01', comment: '', annual_value_actual: '' })
    expect(resultPatchOf(d, b)).toEqual({})
    expect(resultPatchOf({ ...d, actual: '5 800', comment: ' Deux liaisons rendues ' }, b)).toEqual({ actual: 5800, comment: 'Deux liaisons rendues' })
    expect(resultPatchOf({ ...d, actual: 'non' }, b)).toBeNull()
    expect(resultPatchOf({ ...d, actual: '1' }, b, false)).toEqual({})
    expect(resultPatchOf(resultDraftOf(null), null)).toEqual({})
  })

  it('dit le bilan de clôture', () => {
    const empty = { delivered: null, adopted: null, note: null, on: null }
    expect(outcomeWritten(empty)).toBe(false)
    expect(outcomeText(empty)).toBe('')
    expect(outcomeText({ ...empty, delivered: 'partial', adopted: 'too_early' })).toBe('Livré : en partie · Adopté : trop tôt pour le dire')
    expect(outcomeWritten({ ...empty, adopted: 'no' })).toBe(true)
  })
})

describe('retour sur investissement (lot RB, rc.21)', () => {
  it('envoie la nature, et le gain seulement pour un bénéfice financier', async () => {
    const { emptyDraft, inputOf } = await import('./benefits')
    const fin = inputOf({ ...emptyDraft, label: 'Licences', nature: 'financial', annual_value: '30 000', value_years: '4' })
    expect(fin).toMatchObject({ nature: 'financial', annual_value: 30000, value_years: 4 })
    const fun = inputOf({ ...emptyDraft, label: 'Démarches', nature: 'functional', annual_value: '30 000' })
    expect(fun).toMatchObject({ nature: 'functional', annual_value: null, value_years: null })
    expect(inputOf({ ...emptyDraft, label: 'Licences', nature: 'financial', value_years: '0' })).toBeNull()
    // Sans les montants, aucun gain ne part
    expect(inputOf({ ...emptyDraft, label: 'Licences', nature: 'financial', annual_value: '1' }, false)).not.toHaveProperty('annual_value')
  })
  it('écrit le retour et le délai en clair', async () => {
    const { ratioText, yearsText } = await import('./benefits')
    expect(ratioText(1)).toBe('+100 %')
    expect(ratioText(-0.25)).toBe('-25 %')
    expect(ratioText(null)).toBeNull()
    expect(yearsText(2.5)).toBe('2,5 ans')
    expect(yearsText(1)).toBe('1 an')
  })
  it('dit quand le coût n’est pas couvert sur la période (1.1.6, revue externe du 15/12)', async () => {
    const { paybackText } = await import('./benefits')
    expect(paybackText(2.5)).toBe('rentabilisé en 2,5 ans')
    expect(paybackText(null)).toBe('non atteint sur la période')
    const { loadLang, setDictForTests, setLangForTests } = await import('./i18n')
    setLangForTests('en')
    await loadLang()
    try {
      expect(paybackText(4)).toBe('paid back in 4 years')
      expect(paybackText(null)).toBe('not reached within the period')
    } finally {
      setLangForTests('fr')
      setDictForTests({})
    }
  })

  it('explique coût de fonctionnement, flux, VAN et TRI (rc.21.1)', async () => {
    const { rateText, roiExplanations } = await import('./benefits')
    expect(rateText(0.0793)).toBe('7,9 %')
    expect(rateText(null)).toBeNull()
    const money = (n: number) => `${n} €`
    const r = { annual_gain: 30000, running_cost: 5000, net_annual_gain: 25000, cost_planned: 100000, discount_rate: 0.05, cash_flows: [-100000, 25000, 25000], npv: 8236, irr: 0.0793 }
    const out = roiExplanations(r, money)
    expect(out.map((x) => x.label)).toEqual(['Gain net', 'Flux', 'VAN', 'TRI'])
    expect(out[0].text).toContain('25000 €')
    expect(out[2].text).toContain('5 %')
    expect(out[3].text).toContain('7,9 %')
    expect(roiExplanations({ ...r, running_cost: 0, cash_flows: null, npv: null, irr: null, discount_rate: null }, money)).toEqual([])
    expect(roiExplanations({ ...r, irr: null }, money)[3].text).toContain('Aucun')
  })
})

describe('valeurs en anglais', () => {
  it('place la monnaie devant, traduit la période et colle le pourcentage', async () => {
    const { setLangForTests } = await import('./i18n')
    setLangForTests('en')
    try {
      expect(valueText(78, 'k€/an')).toBe('€78k/year')
      expect(valueText(60, '€/an')).toBe('€60/year')
      expect(valueText(15, 'tickets/mois')).toBe('15 tickets/month')
      expect(valueText(98, '%')).toBe('98%')
    } finally {
      setLangForTests('fr')
    }
    expect(valueText(98, '%')).toBe('98 %')
  })
})
