// @vitest-environment jsdom
// Composants visuels (0.7.3, variantes fermées) : carte avec ou sans cadre et marge commune,
// pastille à contour, chiffres clés en tuiles.
import { act, type ReactNode } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, describe, expect, it } from 'vitest'

import { stubBrowser } from '../../test/renderScreen'
import { Badge } from './Badge'
import { Card } from './Card'
import { Metric, Metrics } from './Metrics'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let root: Root | null = null
let box: HTMLElement | null = null

async function show(node: ReactNode) {
  stubBrowser()
  box = document.createElement('div')
  document.body.appendChild(box)
  await act(async () => {
    root = createRoot(box!)
    root.render(node)
  })
}

afterEach(() => {
  act(() => root?.unmount())
  box?.remove()
  root = null
  box = null
})

describe('Card', () => {
  it('a un cadre par défaut, sans marge imposée', async () => {
    await show(<Card>x</Card>)
    const card = box!.firstElementChild as HTMLElement
    expect(card.className).toContain('sl-card')
    expect(card.className).toContain('border-line')
    expect(card.className).not.toContain('sl-card-pad')
  })
  it('sans cadre ni fond, avec la marge commune', async () => {
    await show(
      <Card variant="plain" pad="md">
        x
      </Card>,
    )
    const card = box!.firstElementChild as HTMLElement
    expect(card.dataset.variant).toBe('plain')
    expect(card.className).toContain('bg-transparent')
    expect(card.className).toContain('sl-card-pad')
  })
})

describe('Badge', () => {
  it('a un contour, et garde son mot', async () => {
    await show(<Badge tone="outline">Archivé</Badge>)
    const badge = box!.querySelector('.sl-badge') as HTMLElement
    expect(badge.className).toContain('border-line-strong')
    expect(badge.textContent).toBe('Archivé')
  })
})

describe('Metrics', () => {
  it('suit le style par défaut et force les tuiles sur demande', async () => {
    await show(
      <>
        <Metrics label="A">
          <Metric label="Projets" value="2" />
        </Metrics>
        <Metrics label="B" variant="tiles">
          <Metric label="Projets" value="2" />
        </Metrics>
      </>,
    )
    const [a, b] = [...box!.querySelectorAll('.sl-metrics')] as HTMLElement[]
    expect(a.dataset.variant).toBeUndefined()
    expect(b.dataset.variant).toBe('tiles')
  })
})
