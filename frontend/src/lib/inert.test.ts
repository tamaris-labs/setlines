// @vitest-environment jsdom
import { describe, expect, it } from 'vitest'

import { inertSiblings } from './inert'

describe('inertSiblings (RGAA 12.8)', () => {
  it('rend inerte ce que cache le panneau, puis rend l’état d’avant', () => {
    document.body.innerHTML = '<div id="shell"><main id="m"></main><nav id="n" inert></nav><section id="keep" data-render-pane></section><aside id="p"></aside></div><div id="portal"></div>'
    const el = (id: string) => document.getElementById(id) as HTMLElement
    const restore = inertSiblings(el('p'), (c) => c.hasAttribute('data-render-pane'))
    expect(el('m').hasAttribute('inert')).toBe(true)
    expect(el('n').hasAttribute('inert')).toBe(true)
    expect(el('keep').hasAttribute('inert')).toBe(false)
    expect(el('p').hasAttribute('inert')).toBe(false)
    expect(el('portal').hasAttribute('inert')).toBe(false)
    restore()
    expect(el('m').hasAttribute('inert')).toBe(false)
    // Déjà inerte avant : le reste
    expect(el('n').hasAttribute('inert')).toBe(true)
  })

  it('rend inerte un frère monté après l’ouverture', async () => {
    document.body.innerHTML = '<div id="shell"><aside id="p"></aside></div>'
    const panel = document.getElementById('p') as HTMLElement
    const restore = inertSiblings(panel)
    const late = document.createElement('div')
    panel.parentElement!.appendChild(late)
    await new Promise((r) => setTimeout(r, 0))
    expect(late.hasAttribute('inert')).toBe(true)
    restore()
    expect(late.hasAttribute('inert')).toBe(false)
  })
})
