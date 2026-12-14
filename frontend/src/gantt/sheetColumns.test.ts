import { describe, expect, it } from 'vitest'

import { clampColumn, EXTRA_COLUMNS, fitSheet, FRISE_SHARE, LABEL_COMFORT, maxExtra, readChosen, readExtra, SHEET_COLUMNS, sheetColumns, shortName, storeChosen, storeExtra, toggleExtra, type SheetKey } from './sheetColumns'

const memory = () => {
  const m = new Map<string, string>()
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v), removeItem: (k: string) => void m.delete(k) }
}

const sum = (w: Record<SheetKey, number>) => Object.values(w).reduce((a, b) => a + b, 0)

describe('colonnes du tableur (N17)', () => {
  it('garde la frise lisible sur un écran de 1366 px', () => {
    // 1366 px moins le menu latéral et les marges : environ 1060 px pour le Gantt
    for (const available of [1060, 1100, 1180]) {
      const { label, widths } = fitSheet(available, 320)
      const frise = available - label - sum(widths)
      expect(frise).toBeGreaterThanOrEqual(Math.round(available * FRISE_SHARE))
      // Les dates gardent leur année et leur calendrier
      expect(widths.start).toBeGreaterThanOrEqual(112)
      expect(widths.end).toBeGreaterThanOrEqual(112)
      expect(label).toBeGreaterThanOrEqual(150)
    }
  })

  it('ne touche à rien quand la place suffit', () => {
    const { label, widths } = fitSheet(1900, 300)
    expect(label).toBe(300)
    for (const c of SHEET_COLUMNS) expect(widths[c.key]).toBe(c.width)
  })

  it('à 1366 px, les colonnes cèdent avant les noms (contrôle de la 0.1.12)', () => {
    // Largeur du Gantt sur un écran de 1366 px, menu ouvert (mesurée : 1114 à 1120 px)
    const { label, widths } = fitSheet(1120, 320)
    expect(label).toBeGreaterThanOrEqual(LABEL_COMFORT)
    expect(widths.owner).toBeLessThan(140)
    expect(1120 - label - sum(widths)).toBeGreaterThanOrEqual(Math.round(1120 * FRISE_SHARE))
  })

  it('respecte une largeur tirée à la main, les autres cèdent', () => {
    const { widths } = fitSheet(1060, 300, { owner: 220 })
    expect(widths.owner).toBe(220)
    expect(widths.preds).toBeLessThan(76)
  })

  it('borne une largeur tirée à la main', () => {
    expect(clampColumn('start', 40)).toBe(112)
    expect(clampColumn('owner', 900)).toBe(300)
  })

  it('garde les largeurs choisies dans le navigateur', () => {
    const s = memory()
    expect(readChosen(s)).toEqual({})
    storeChosen({ owner: 180, preds: 10 }, s)
    expect(readChosen(s)).toEqual({ owner: 180, preds: 48 })
    storeChosen({}, s)
    expect(readChosen(s)).toEqual({})
    expect(readChosen({ getItem: () => 'pas du json' })).toEqual({})
  })
})

describe('noms abrégés de la colonne Responsable (P28)', () => {
  it('garde le prénom et l’initiale du nom', () => {
    expect(shortName('Julie Bernard')).toBe('Julie B.')
    expect(shortName('Jean-Paul de Lattre')).toBe('Jean-Paul d. L.')
    expect(shortName('Admin')).toBe('Admin')
  })
})

describe('colonnes au choix (0.4.0)', () => {
  it('garde les six colonnes tant que rien n’est ajouté', () => {
    expect(sheetColumns([], 1900, true).map((c) => c.key)).toEqual(SHEET_COLUMNS.map((c) => c.key))
  })

  it('ajoute les colonnes choisies, sous un plafond selon la largeur', () => {
    const all = EXTRA_COLUMNS.map((c) => c.key)
    expect(sheetColumns(all, 1100, true)).toHaveLength(6 + maxExtra(1100))
    expect(sheetColumns(all, 2000, true)).toHaveLength(6 + all.length)
    expect(maxExtra(1100)).toBeLessThan(maxExtra(1600))
  })

  it('sans référence figée, ni écart, ni dates de référence ou réelles', () => {
    const keys = sheetColumns(['progress', 'gap', 'actualStart', 'refEnd'], 2000, false).map((c) => c.key)
    expect(keys).toEqual([...SHEET_COLUMNS.map((c) => c.key), 'progress'])
  })

  it('les dates réelles remplacent celles de la référence', () => {
    expect(toggleExtra(['refStart', 'refEnd', 'team'], 'actualStart')).toEqual(['team', 'actualStart'])
    expect(toggleExtra(['actualStart', 'team'], 'refStart')).toEqual(['team', 'refStart'])
    expect(toggleExtra(['team'], 'team')).toEqual([])
  })

  it('garde le choix dans le navigateur et ignore l’inconnu', () => {
    const s = memory()
    storeExtra(['progress', 'team'], s)
    expect(readExtra(s)).toEqual(['progress', 'team'])
    s.setItem('setline.gantt.sheetExtra', JSON.stringify(['team', 'salaire']))
    expect(readExtra(s)).toEqual(['team'])
    storeExtra([], s)
    expect(readExtra(s)).toEqual([])
  })

  it('une colonne ajoutée cède avant les six du tableur', () => {
    const columns = sheetColumns(['team'], 1100, true)
    const { widths } = fitSheet(1100, 320, {}, {}, columns)
    expect(widths.team).toBe(80)
    expect(widths.start).toBeGreaterThanOrEqual(112)
  })
})

describe('cellules entières sous la pression (vérification 0.4.0)', () => {
  it('« 100 % » et les dates gardent leur place quand trois colonnes sont ajoutées', () => {
    const columns = sheetColumns(['progress', 'remaining', 'effort'], 1190, false)
    const { widths } = fitSheet(1190, 320, {}, {}, columns)
    expect(widths.progress).toBeGreaterThanOrEqual(64)
    expect(widths.start).toBeGreaterThanOrEqual(112)
    expect(widths.end).toBeGreaterThanOrEqual(112)
  })
})
