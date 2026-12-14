import { describe, expect, it } from 'vitest'

import { EN } from './locales/en'

/** Retour du 30 octobre : aucune trace visible du développement par IA dans l'interface. */
const sources = import.meta.glob('../**/*.{ts,tsx}', { query: '?raw', import: 'default', eager: true }) as Record<string, string>
/** Le paramétrage de l'assistant (fournisseur, modèle) est le seul écran à les nommer */
const isSetup = (path: string) => path.endsWith('SetupPage.tsx') || path.endsWith('AiSettingsPanel.tsx')

describe('aucune trace du développement par IA', () => {
  it('ne nomme Claude nulle part, hors choix du fournisseur de l’assistant', () => {
    const found = Object.entries(sources)
      .filter(([path]) => !path.endsWith('.test.ts') && !isSetup(path) && !path.endsWith('locales/en.ts'))
      // L'identifiant technique du fournisseur (« anthropic ») n'est pas affiché
      .filter(([, text]) => /claude/i.test(text) || /Anthropic/.test(text))
      .map(([path]) => path)
    expect(found).toEqual([])
  })
  it('ne montre le fournisseur et le modèle qu’au paramétrage', () => {
    const found = Object.entries(sources)
      // api/ai.ts (types de l'assistant) et api/schema.ts (types générés depuis le serveur, A3.2) :
      // des types, effacés au build
      .filter(([path]) => !path.endsWith('.test.ts') && !isSetup(path) && !path.endsWith('/api/ai.ts') && !path.endsWith('/api/schema.ts') && !path.endsWith('locales/en.ts'))
      .filter(([, text]) => /provider_label|\bs\.model\b/.test(text))
      .map(([path]) => path)
    expect(found).toEqual([])
  })
  it('ne nomme le fournisseur, en anglais, que pour les textes du paramétrage', () => {
    // Le dictionnaire anglais (rc.20) traduit les textes de tous les écrans : un nom de
    // fournisseur n'y est permis que pour un texte écrit dans le paramétrage
    const setup = Object.entries(sources).filter(([path]) => isSetup(path)).map(([, text]) => text).join(' ')
    const found = Object.entries(EN)
      .filter(([fr, en]) => /claude|Anthropic|provider_label/i.test(fr + en))
      .filter(([fr]) => !setup.includes(JSON.stringify(fr).slice(1, -1)) && !setup.includes(fr))
      .map(([fr]) => fr)
    expect(found).toEqual([])
  })
})
