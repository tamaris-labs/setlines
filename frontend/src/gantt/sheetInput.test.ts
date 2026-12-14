import { describe, expect, it } from 'vitest'

import { durationLabel, linkText, parseActual, parseDuration, parseEnd, parsePredecessors, parseProgress, parseStart, predecessorText } from './sheetInput'

describe('prédécesseurs saisis dans le tableur (N17)', () => {
  const rows = [{ id: 'ph', isPhase: true }, { id: 'a' }, { id: 'b' }, { id: 'm' }]

  it('lit des numéros de ligne, quel que soit le séparateur', () => {
    expect(parsePredecessors('2, 3', 'm', rows)).toMatchObject({ ok: true, ids: ['a', 'b'] })
    expect(parsePredecessors('3;2 3', 'm', rows)).toMatchObject({ ok: true, ids: ['b', 'a'] })
    expect(parsePredecessors('  ', 'm', rows)).toEqual({ ok: true, ids: [], links: {} })
  })

  it('refuse un numéro inconnu, une phase, la ligne elle-même ou du texte', () => {
    expect(parsePredecessors('9', 'm', rows).ok).toBe(false)
    expect(parsePredecessors('1', 'm', rows).ok).toBe(false)
    expect(parsePredecessors('4', 'm', rows).ok).toBe(false)
    expect(parsePredecessors('Analyse', 'm', rows).ok).toBe(false)
  })

  it('affiche les numéros dans l’ordre', () => {
    expect(predecessorText(['b', 'a', 'x'], new Map([['a', 2], ['b', 3]]))).toBe('2, 3')
  })
})

// Lundi 29 juin 2026 : origine du planning de l'audit (A1)
const origin = Date.parse('2026-06-29T00:00:00Z')
const shown = (day: number) => new Date(origin + day * 86_400_000).toISOString().slice(0, 10)

describe('saisie du début (audit 0.1.10, A1)', () => {
  it('accepte une date complète et plausible', () => {
    expect(parseStart('2026-07-15', origin, shown)).toEqual({ ok: true, value: 16 })
    expect(parseStart('2027-07-15', origin, shown)).toEqual({ ok: true, value: 381 })
  })

  it("refuse l'an 0002 que donne la frappe chiffre par chiffre", () => {
    const r = parseStart('0002-07-15', origin, shown)
    expect(r.ok).toBe(false)
    expect(!r.ok && r.error).toMatch(/2000 et 2100/)
  })

  it('refuse une année au-delà de 2100', () => {
    expect(parseStart('2101-01-01', origin, shown).ok).toBe(false)
    expect(parseStart('2099-12-31', origin, shown).ok).toBe(true)
  })

  it("refuse une date antérieure à l'origine au lieu de la plaquer en silence", () => {
    const r = parseStart('2026-06-01', origin, shown)
    expect(r.ok).toBe(false)
    expect(!r.ok && r.error).toMatch(/antérieure au début du planning \(2026-06-29\)/)
  })

  it('refuse une date incomplète ou vide', () => {
    expect(parseStart('', origin, shown).ok).toBe(false)
    expect(parseStart('2027-07', origin, shown).ok).toBe(false)
  })
})

describe('saisie de la fin (A6)', () => {
  it('donne la durée, fin comprise', () => {
    expect(parseEnd('2026-07-01', origin, 2, shown)).toEqual({ ok: true, value: 1 })
    expect(parseEnd('2026-07-10', origin, 2, shown)).toEqual({ ok: true, value: 10 })
  })

  it('refuse une fin avant le début, avec un message', () => {
    const r = parseEnd('2026-06-30', origin, 2, shown)
    expect(r.ok).toBe(false)
    expect(!r.ok && r.error).toMatch(/précéder le début/)
  })

  it('refuse une fin qui dépasse la durée maximale (2040)', () => {
    expect(parseEnd('2040-01-01', origin, 2, shown).ok).toBe(false)
  })
})

describe('saisie de la durée (A6)', () => {
  it('accepte un entier de 1 à 3650', () => {
    expect(parseDuration('1')).toEqual({ ok: true, value: 1 })
    expect(parseDuration(' 12 ')).toEqual({ ok: true, value: 12 })
    expect(parseDuration('3650')).toEqual({ ok: true, value: 3650 })
  })

  it('refuse 0, le vide, 1,5 et 99999 au lieu de les convertir en silence', () => {
    for (const raw of ['0', '', '1,5', '1.5', '-3', 'abc', '99999']) expect(parseDuration(raw).ok, raw).toBe(false)
  })

  it('accorde le libellé au singulier', () => {
    expect(durationLabel('Audit', 1)).toBe('« Audit » : 1 jour')
    expect(durationLabel('Audit', 4)).toBe('« Audit » : 4 jours')
  })
})

describe('liens typés dans la colonne Préd. (0.4.0)', () => {
  const rows = [{ id: 'p', isPhase: true }, { id: 'a' }, { id: 'b' }, { id: 'm' }]

  it('lit la notation française et les codes de MS Project', () => {
    const r = parsePredecessors('2DD+2j, 3ff', 'm', rows)
    expect(r).toEqual({ ok: true, ids: ['a', 'b'], links: { a: { type: 'SS', lag: 2 }, b: { type: 'FF', lag: 0 } } })
    expect(parsePredecessors('3 DF - 1 jour', 'm', rows)).toMatchObject({ links: { b: { type: 'SF', lag: -1 } } })
    expect(parsePredecessors('2SS', 'm', rows)).toMatchObject({ links: { a: { type: 'SS', lag: 0 } } })
    expect(parsePredecessors('2-3', 'm', rows)).toMatchObject({ links: { a: { type: 'FS', lag: -3 } } })
  })

  it('refuse un type inconnu ou un décalage démesuré', () => {
    expect(parsePredecessors('2XY', 'm', rows).ok).toBe(false)
    expect(parsePredecessors('2DD+400j', 'm', rows).ok).toBe(false)
  })

  it('écrit le type à l’écran, rien pour un fin-début simple', () => {
    const numbers = new Map([['a', 2], ['b', 3]])
    expect(predecessorText(['b', 'a'], numbers, { a: { type: 'SS', lag: 2 }, b: { type: 'FS', lag: 0 } })).toBe('2DD+2j, 3')
    expect(linkText({ type: 'SF', lag: -1 })).toBe('DF-1j')
    expect(linkText({ type: 'FS', lag: 3 })).toBe('FD+3j')
  })
})

describe('dates réelles et avancement saisis (0.4.0)', () => {
  const origin = Date.parse('2027-01-04T00:00:00Z')
  it('une date réelle vide se retire, une date complète se garde', () => {
    expect(parseActual('', origin)).toEqual({ ok: true, value: undefined })
    expect(parseActual('2027-01-06', origin)).toEqual({ ok: true, value: 2 })
    expect(parseActual('2027-01', origin).ok).toBe(false)
  })
  it("l'avancement est un entier de 0 à 100, « % » toléré", () => {
    expect(parseProgress('45 %')).toEqual({ ok: true, value: 45 })
    expect(parseProgress('100')).toEqual({ ok: true, value: 100 })
    expect(parseProgress('101').ok).toBe(false)
    expect(parseProgress('4,5').ok).toBe(false)
  })
})
