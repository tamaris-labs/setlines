import { describe, expect, it } from 'vitest'

import { readable, section, sectionsWith } from './suivi'

const doc = `# Suivi

## Ce qui vous revient

- [ ] Vérifier le DKIM
- [x] Réception confirmée

### Détail

Voir [l'étude](etudes/x.md) et \`verifier.sh\`.

## Journal

Rien.
`

describe('suivi interne', () => {
  it('rend le texte lisible : ni lien, ni code, ni case Markdown', () => {
    const text = readable(doc)
    expect(text).toContain("Voir l'étude et verifier.sh.")
    expect(text).toContain('- À faire : Vérifier le DKIM')
    expect(text).toContain('- Fait : Réception confirmée')
  })

  it('isole une section, sous-titres compris, jusqu’au titre de même niveau', () => {
    const part = section(doc, 'Ce qui vous revient')
    expect(part).toContain('### Détail')
    expect(part).not.toContain('Journal')
    expect(section(doc, 'Absente')).toBe('')
  })

  it('cherche par section, sans tenir compte des accents ni de la casse', () => {
    expect(sectionsWith(doc, 'RIEN')).toBe('## Journal\n\nRien.')
    expect(sectionsWith(doc, 'etude')).toContain('### Détail')
    expect(sectionsWith(doc, '')).toBe(doc)
    expect(sectionsWith(doc, 'introuvable')).toBe('')
  })
})
