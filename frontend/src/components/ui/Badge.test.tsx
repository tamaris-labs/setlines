import { readFileSync } from 'node:fs'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import { Badge } from './Badge'

const registre = readFileSync(new URL('../../styles/registre.css', import.meta.url), 'utf8')

describe('Badge : signe de forme de l’état de la mer (question 6, 0.7.3)', () => {
  it('précède le mot d’un signe distinct par état, caché au lecteur d’écran', () => {
    for (const [tone, sign] of [['calm', '●'], ['swell', '▲'], ['rough', '■']] as const) {
      expect(renderToStaticMarkup(<Badge tone={tone}>mot</Badge>)).toContain(`<span aria-hidden="true" class="sl-badge-sign">${sign}</span>mot`)
    }
  })
  it('aucun signe pour les autres tons, ni sur la pastille météo qui a son pictogramme', () => {
    for (const tone of ['neutral', 'accent', 'outline'] as const) {
      expect(renderToStaticMarkup(<Badge tone={tone}>x</Badge>)).not.toContain('sl-badge-sign')
    }
    expect(renderToStaticMarkup(<Badge tone="rough" sign={false}>x</Badge>)).not.toContain('sl-badge-sign')
  })
  it('le signe ne paraît qu’en Registre', () => {
    expect(registre).toMatch(/\.sl-badge-sign \{\s*display: none;/)
    expect(registre).toMatch(/\[data-style='registre'\] \.sl-badge-sign \{\s*display: inline;/)
  })
})
