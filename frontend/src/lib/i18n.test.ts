import fs from 'node:fs'
import path from 'node:path'
import ts from 'typescript'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { browserLang, englishTypography, labelColon, percentText, PRIVATE, pseudo, setDictForTests, setLangForTests, setSectorForTests, tr } from './i18n'
import { EN } from './locales/en'
// @ts-expect-error script Node sans types
import { englishKeys, keysOf } from '../../scripts/i18n-missing.mjs'

afterEach(() => setLangForTests('fr'))

describe('typographie anglaise', () => {
  it('retire l’espace avant : ; ? ! et avant % après un nombre', () => {
    expect(englishTypography('Calme : {n}')).toBe('Calme: {n}')
    expect(englishTypography('{n} % réalisé ; et ? oui !')).toBe('{n}% réalisé; et? oui!')
    expect(englishTypography('Taux en %')).toBe('Taux en %')
    setLangForTests('en')
    expect(labelColon('Calm')).toBe('Calm: ')
    setLangForTests('fr')
    expect(labelColon('Calme')).toBe('Calme : ')
  })

  it('s’applique aux textes traduits en anglais seulement', () => {
    setDictForTests({ '{template} : {n}': '{template} : {n}', 'Contexte :': 'Context :' })
    expect(tr('{template} : {n}', { template: 'Calm', n: 12 })).toBe('Calm : 12')
    setLangForTests('en')
    expect(tr('{template} : {n}', { template: 'Calm', n: 12 })).toBe('Calm: 12')
    expect(tr('Contexte :')).toBe('Context:')
    expect(percentText(12)).toBe('12%')
    setLangForTests('fr')
    expect(percentText(12)).toBe('12 %')
  })
})

describe('tr', () => {
  it('rend le français tel quel, avec ses variables', () => {
    expect(tr('Portefeuille')).toBe('Portefeuille')
    expect(tr('{n} projets', { n: 3 })).toBe('3 projets')
    expect(tr('Bonjour {nom}', {})).toBe('Bonjour {nom}')
  })

  it('traduit en anglais, et retombe sur le français pour un texte inconnu', () => {
    setLangForTests('en')
    setDictForTests(EN)
    const [fr, en] = Object.entries(EN)[0] ?? ['Portefeuille', 'Portefeuille']
    expect(tr(fr)).toBe(en)
    expect(tr('Texte qui n’existe pas')).toBe('Texte qui n’existe pas')
  })

  it('allonge la pseudo-langue de 40 % sans toucher aux variables', () => {
    const p = pseudo('Enregistrer {n} projets')
    expect(p).toContain('{n}')
    expect(p.length).toBeGreaterThanOrEqual(Math.round('Enregistrer {n} projets'.length * 1.4))
    setLangForTests('pseudo')
    expect(tr('Projets de {nom}', { nom: 'Orvane' })).toContain('Orvane')
  })
})

// --- Texte oublié : écrit en dur dans un écran au lieu de passer par tr() ---

const SRC = path.resolve(__dirname, '..')
const DISPLAY_ATTRS = new Set(['title', 'aria-label', 'placeholder', 'alt', 'label', 'description', 'hint'])
const LETTERS = /[A-Za-zÀ-ÖØ-öø-ÿ]{2,}/
/** Exemple de saisie ou code (« BC-2026-075 », « dsi@commune.fr », « SIRET ») : pas une phrase. */
const sample = (v: string) => !/\s/.test(v) && (/[@./0-9…]/.test(v) || /^[A-Z]{2,6}$/.test(v))
/** Noms propres ou unités, identiques dans toutes les langues. */
const SAME = /^(Setlines|setlines|Kanban|Scrum|Gantt|Outlook|Teams|Slack|Mattermost|Microsoft|Markdown|Word|PDF|CSV|ICS|MCP|API|IA|AI|ClamAV|Caddy|PowerPoint|Excel|OpenAI|Anthropic|Mistral|ProConnect|M57|AP\/CP|CAPEX|OPEX|HT|TTC|ETP|J\/H|Ko|Mo|Go|To|km|px|OK|Ctrl|Alt|Maj|Tab|Esc|Entrée)$/

function files(dir: string): string[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = path.join(dir, e.name)
    // La console (rc.22, #177) ne sert qu'aux opérateurs de la plateforme : en français seulement
    if (e.isDirectory()) return e.name === 'locales' || e.name === 'console' ? [] : files(p)
    return /\.tsx$/.test(e.name) && !/\.test\.tsx$/.test(e.name) ? [p] : []
  })
}

function forgotten(file: string): string[] {
  const text = fs.readFileSync(file, 'utf8')
  const sf = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX)
  const found: string[] = []
  const where = (n: ts.Node) => `${path.relative(SRC, file)}:${sf.getLineAndCharacterOfPosition(n.getStart(sf)).line + 1}`
  const visit = (n: ts.Node) => {
    if (ts.isJsxText(n)) {
      const v = n.text.replace(/&\w+;/g, ' ').replace(/\s+/g, ' ').trim()
      if (LETTERS.test(v) && !v.split(/\s+/).every((w) => SAME.test(w.replace(/[^\w/]/g, '')))) found.push(`${where(n)} « ${v} »`)
    }
    if (ts.isJsxAttribute(n) && n.initializer && ts.isStringLiteral(n.initializer)) {
      const name = n.name.getText(sf)
      const v = n.initializer.text
      if (DISPLAY_ATTRS.has(name) && LETTERS.test(v) && !SAME.test(v) && !sample(v)) found.push(`${where(n)} ${name}="${v}"`)
    }
    ts.forEachChild(n, visit)
  }
  visit(sf)
  return found
}

describe('textes de l’interface', () => {
  it('passent tous par tr() (relancer scripts/i18n-wrap.mjs, ou écrire tr(…))', () => {
    const all = files(SRC).flatMap(forgotten)
    expect(all).toEqual([])
  })
})

describe('anglais', () => {
  it('traduit chaque texte de l’interface (node scripts/i18n-missing.mjs liste les manques)', () => {
    const en = englishKeys() as Set<string>
    const missing = [...(keysOf() as Map<string, string>)].filter(([k]) => !en.has(k))
    expect(missing).toEqual([])
  })

  it('garde les {variables} de chaque texte', () => {
    const vars = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort().join()
    const wrong = Object.entries(EN).filter(([fr, en]) => vars(fr) !== vars(en))
    expect(wrong).toEqual([])
  })
})

describe('langue du compte (lot LA, rc.21)', () => {
  it('ne recharge pas sans langue de compte, ni quand elle est déjà la bonne', async () => {
    const { followAccountLang, setLangForTests } = await import('./i18n')
    setLangForTests('fr')
    expect(followAccountLang(null)).toBe(false)
    expect(followAccountLang(undefined)).toBe(false)
    expect(followAccountLang('fr')).toBe(false)
  })
  it('ne remplace jamais la pseudo-langue des relevés', async () => {
    const { followAccountLang, setLangForTests } = await import('./i18n')
    setLangForTests('pseudo')
    expect(followAccountLang('en')).toBe(false)
    setLangForTests('fr')
  })
  it('passe à la langue du compte et la garde dans le navigateur', async () => {
    const { followAccountLang, setLangForTests } = await import('./i18n')
    setLangForTests('fr')
    const replace = vi.fn()
    const stored = new Map<string, string>()
    vi.stubGlobal('location', { href: 'http://localhost/?lang=fr#/accueil', replace })
    vi.stubGlobal('localStorage', { setItem: (k: string, v: string) => stored.set(k, v), getItem: (k: string) => stored.get(k) ?? null })
    expect(followAccountLang('en')).toBe(true)
    expect(stored.get('setline.lang')).toBe('en')
    expect(replace).toHaveBeenCalledWith('http://localhost/#/accueil')
    vi.unstubAllGlobals()
  })
})

describe('vocabulaire d’entreprise (audit privé, C30)', () => {
  it('remplace les libellés propres aux collectivités, dans les deux langues', () => {
    setLangForTests('fr')
    setSectorForTests('private')
    expect(tr('Achats et marchés')).toBe('Achats et contrats')
    expect(tr('Plan pluriannuel')).toBe('Plan stratégique')
    setLangForTests('en')
    setDictForTests(EN)
    expect(tr('Projets par direction')).toBe('Projects by entity')
    setSectorForTests('public')
    expect(tr('Projets par direction')).toBe('Projects by department')
    setLangForTests('fr')
    setDictForTests({})
  })
})

describe('langue du navigateur (0.2.1, L1)', () => {
  it('un navigateur anglais arrive en anglais, les autres en français', () => {
    expect(browserLang(['en-GB', 'en'])).toBe('en')
    expect(browserLang(['de-DE', 'en-US'])).toBe('en')
    expect(browserLang(['fr-FR', 'en'])).toBe('fr')
    expect(browserLang(['de-DE'])).toBe('fr')
    expect(browserLang(undefined)).toBe('fr')
  })
})

describe('vocabulaire d’entreprise en anglais', () => {
  it('chaque variante d’entreprise a sa traduction anglaise (sinon le texte reste en français)', () => {
    const missing = Object.entries(PRIVATE).filter(([fr, variant]) => fr in EN && !(variant in EN)).map(([, v]) => v)
    expect(missing).toEqual([])
  })
})

describe('accords relevés par les profils (0.8.6)', () => {
  it('une seule autre décision au singulier, « an » devant une voyelle', () => {
    expect(EN['1 autre décision attend']).toBe('1 other decision is waiting')
    // Pas d'espace avant le point-virgule en anglais (relecture des captures, 1.0.3)
    expect(EN[' ;']).toBe(';')
    expect(Object.values(EN).filter((v) => /\bA (?:overloaded|[aeiou]\w*ed\b)/.test(v))).toEqual([])
  })
})
