// @vitest-environment jsdom
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import { alignCodes, CodedName, CodeMark } from './CodeMark'

const tokens = readFileSync(resolve(__dirname, '../../styles/tokens.css'), 'utf8')

function text(html: string): string {
  return html.replace(/<[^>]+>/g, '')
}

// Règle des codes courts (1.2.0, docs/etudes/codes-courts/README.md, point 7) : vérifiée sur le
// composant commun de ligne et de titre, plutôt que sur une liste d'écrans écrite à la main
describe('Codes courts : code et nom', () => {
  it('le code se lit devant le nom, séparé : « P-22 Cuisine centrale »', () => {
    expect(text(renderToStaticMarkup(<CodedName code="P-22" name="Cuisine centrale" />))).toBe('P-22 Cuisine centrale')
  })
  it('le code ne se coupe jamais : c’est le nom qui se tronque', () => {
    const html = renderToStaticMarkup(<CodedName code="DC-128" name="Un titre" />)
    expect(html).toMatch(/class="[^"]*shrink-0[^"]*whitespace-nowrap[^"]*">DC-128</)
    expect(html).toMatch(/data-coded-name="" title="Un titre" class="min-w-0 truncate"/)
  })
  it('un nom tronqué se lit en entier au survol (1.2.1)', () => {
    expect(renderToStaticMarkup(<CodedName code="R-3" name="Un long libellé de risque" />)).toContain('title="Un long libellé de risque"')
  })
  it('un titre de fiche au téléphone passe sur deux lignes au plus', () => {
    expect(renderToStaticMarkup(<CodedName code="T-45" name="Titre" lines={2} />)).toContain('line-clamp-2')
  })
  it('en liste, le code a une largeur fixe, tirée d’un jeton', () => {
    expect(renderToStaticMarkup(<CodeMark code="P-9" fixed />)).toContain('min-w-[var(--sl-code-width)]')
    expect(renderToStaticMarkup(<CodeMark code="P-9" />)).not.toContain('min-w-')
    expect(tokens).toMatch(/--sl-code-width: \d/)
  })
  it('sans code (objet masqué, ancienne réponse), le nom seul', () => {
    expect(text(renderToStaticMarkup(<CodedName code={null} name="Projet confidentiel" />))).toBe('Projet confidentiel')
  })
})

describe('colonne des codes ajustée à la liste (1.2.1, étude codes-longs)', () => {
  it('prend la largeur du plus long code de la liste, et la reprend quand elle change', async () => {
    const list = document.createElement('ul')
    list.innerHTML = '<li><span data-code-fixed="">T-9998</span></li><li><span data-code-fixed="">T-10001</span></li>'
    document.body.append(list)
    alignCodes(list.querySelector('span'))
    await Promise.resolve()
    expect(list.style.getPropertyValue('--sl-code-width')).toBe('7ch')
    list.innerHTML = '<li><span data-code-fixed="">P-12</span></li>'
    alignCodes(list.querySelector('span'))
    await Promise.resolve()
    expect(list.style.getPropertyValue('--sl-code-width')).toBe('4ch')
    list.remove()
  })
  it('hors liste, la largeur du jeton', () => {
    const lone = document.createElement('span')
    document.body.append(lone)
    expect(() => alignCodes(lone)).not.toThrow()
    lone.remove()
  })
})
