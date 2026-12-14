// @vitest-environment jsdom
// Bouton à deux états (0.7.2, lot 3) : aria-pressed, bascule au clic, tuile qui garde sa mise en page.
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { describe, expect, it, vi } from 'vitest'

import { ToggleButton } from './ToggleButton'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

describe('ToggleButton', () => {
  it('dit son état et demande l’état contraire au clic', async () => {
    const box = document.createElement('div')
    const root = createRoot(box)
    const change = vi.fn()
    await act(async () => root.render(<ToggleButton pressed={false} onPressedChange={change}>Réunions</ToggleButton>))
    const b = box.querySelector('button')!
    expect(b.getAttribute('aria-pressed')).toBe('false')
    expect(b.type).toBe('button')
    await act(async () => b.click())
    expect(change).toHaveBeenCalledWith(true)
    await act(async () => root.render(<ToggleButton pressed variant="tile" className="flex flex-col" onPressedChange={change}>12</ToggleButton>))
    expect(box.querySelector('button')!.getAttribute('aria-pressed')).toBe('true')
    expect(box.querySelector('button')!.className).toContain('flex-col')
    expect(box.querySelector('button')!.className).not.toContain('rounded-full')
    act(() => root.unmount())
  })

  it('bloqué : lisible, annoncé, sans effet au clic (revue des parcours 0.9.2)', async () => {
    const box = document.createElement('div')
    const root = createRoot(box)
    const change = vi.fn()
    await act(async () => root.render(<ToggleButton pressed={false} blocked variant="tile" onPressedChange={change}>Équipe</ToggleButton>))
    const b = box.querySelector('button')!
    expect(b.getAttribute('aria-disabled')).toBe('true')
    expect(b.disabled).toBe(false)
    await act(async () => b.click())
    expect(change).not.toHaveBeenCalled()
    act(() => root.unmount())
  })
})
