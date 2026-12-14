import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import { AssistantClosed } from './AssistantClosed'

const render = (cause?: 'no_link' | 'link_closed' | null) => renderToStaticMarkup(createElement(AssistantClosed, { cause }))

/** Message distinct selon la cause de la fermeture de l’assistant (rc.25, B-13, S-24). */
describe('assistant fermé en démonstration', () => {
  it('lien dont l’assistant est coupé', () => {
    const html = render('link_closed')
    expect(html).toContain('L’assistant est fermé pour ce lien de démonstration.')
    expect(html).not.toContain('sans lien personnel')
  })
  it('démonstration ouverte sans lien personnel', () => {
    const html = render('no_link')
    expect(html).toContain('Démonstration ouverte sans lien personnel : l’assistant n’est pas disponible.')
    expect(html).not.toContain('fermé pour ce lien')
  })
  it('cause inconnue : l’ancien message, réservé aux testeurs invités', () => {
    expect(render(null)).toContain('réservé aux testeurs invités')
  })
})
