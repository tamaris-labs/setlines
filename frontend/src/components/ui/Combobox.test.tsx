// @vitest-environment jsdom
// Liste à recherche (0.4.1, lot 5) : seuils, clavier et annonce des résultats.
import { act, type ReactNode } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { stubBrowser } from '../../test/renderScreen'
import { Combobox, type ComboOption } from './Combobox'
import { Dialog, DialogContent } from './Dialog'
import { Field } from './Field'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const make = (n: number): ComboOption[] => Array.from({ length: n }, (_, i) => ({ id: `p${i}`, label: `Projet ${i}`, hint: i % 2 ? 'Scrum' : 'Kanban' }))

let root: Root | null = null
let box: HTMLElement | null = null

async function show(node: ReactNode) {
  box = document.createElement('div')
  document.body.appendChild(box)
  await act(async () => {
    root = createRoot(box!)
    root.render(node)
  })
}

const input = () => document.querySelector('[role="combobox"]') as HTMLInputElement
const live = () => document.querySelector('[aria-live="polite"]')?.textContent

async function press(key: string) {
  await act(async () => {
    input().dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }))
  })
}

async function type(text: string) {
  await act(async () => {
    const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
    set.call(input(), text)
    input().dispatchEvent(new Event('input', { bubbles: true }))
  })
}

beforeEach(() => {
  stubBrowser(false)
  localStorage.clear()
})

afterEach(() => {
  act(() => root?.unmount())
  box?.remove()
  root = null
  vi.restoreAllMocks()
})

describe('Combobox', () => {
  it('dans un Field, reçoit l’identifiant, l’aide et l’erreur, menu natif comme recherche (0.7.2)', async () => {
    for (const n of [7, 8]) {
      await show(
        <Field label="Équipe" hint="Facultatif" error={n === 8 ? 'Choisissez une équipe.' : undefined}>
          {(id, hint, invalid) => <Combobox id={id} aria-describedby={hint} aria-invalid={invalid} aria-label="Équipe" value="" onChange={() => undefined} options={make(n)} />}
        </Field>,
      )
      const control = document.querySelector(n === 7 ? 'select' : '[role="combobox"]')!
      const label = document.querySelector('label')!
      expect(label.getAttribute('for')).toBe(control.id)
      expect(document.getElementById(control.getAttribute('aria-describedby')!)?.textContent).toBe(n === 8 ? 'Choisissez une équipe.' : 'Facultatif')
      expect(control.getAttribute('aria-invalid')).toBe(n === 8 ? 'true' : null)
      act(() => root?.unmount())
      box?.remove()
      root = null
    }
  })

  it('sous 8 choix, rend un menu natif', async () => {
    await show(<Combobox aria-label="Projet" value="" onChange={() => undefined} options={make(7)} placeholder="Choisir un projet" />)
    expect(document.querySelector('select')).not.toBeNull()
    expect(document.querySelector('[role="combobox"]')).toBeNull()
    expect(document.body.textContent).toContain('Choisir un projet')
  })

  it('à 8 choix, un champ avec recherche qui ne s’ouvre pas tout seul', async () => {
    await show(<Combobox aria-label="Projet" value="" onChange={() => undefined} options={make(8)} />)
    expect(document.querySelector('select')).toBeNull()
    expect(input().getAttribute('aria-expanded')).toBe('false')
    await act(async () => input().focus())
    expect(input().getAttribute('aria-expanded')).toBe('false')
  })

  it('au-delà de 30 choix, la liste s’ouvre à l’activation du champ', async () => {
    await show(<Combobox aria-label="Projet" value="" onChange={() => undefined} options={make(31)} />)
    await act(async () => input().focus())
    expect(input().getAttribute('aria-expanded')).toBe('true')
    expect(document.querySelectorAll('[role="option"]')).toHaveLength(31)
    expect(live()).toBe('31 résultats')
  })

  it('flèche bas puis Entrée choisit, et le choix devient récent', async () => {
    const onChange = vi.fn()
    await show(<Combobox aria-label="Projet" value="" onChange={onChange} options={make(10)} recentKey="project" />)
    await press('ArrowDown')
    expect(input().getAttribute('aria-expanded')).toBe('true')
    expect(input().getAttribute('aria-activedescendant')).toBeTruthy()
    await press('ArrowDown')
    await press('Enter')
    expect(onChange).toHaveBeenCalledWith('p1')
    expect(localStorage.getItem('setlines.recent.project')).toBe('["p1"]')
    expect(input().getAttribute('aria-expanded')).toBe('false')
  })

  it('annonce « Aucun résultat » et filtre sans accents', async () => {
    await show(<Combobox aria-label="Projet" value="" onChange={() => undefined} options={[...make(8), { id: 'x', label: 'Énergie' }]} />)
    await press('ArrowDown')
    await type('energie')
    expect(document.querySelectorAll('[role="option"]')).toHaveLength(1)
    expect(live()).toBe('1 résultat')
    await type('zzz')
    expect(live()).toBe('Aucun résultat')
    expect(document.querySelector('[role="listbox"]')?.textContent).toContain('Aucun résultat')
  })

  it('Échap ferme la liste', async () => {
    await show(<Combobox aria-label="Projet" value="" onChange={() => undefined} options={make(10)} />)
    await press('ArrowDown')
    await press('Escape')
    expect(input().getAttribute('aria-expanded')).toBe('false')
    expect(document.querySelector('[role="listbox"]')).toBeNull()
  })

  it('Échap dans une fenêtre ferme la liste, pas la fenêtre', async () => {
    const closed = vi.fn()
    await show(
      <Dialog open onOpenChange={closed}>
        <DialogContent title="Nouvelle tâche">
          <Combobox aria-label="Projet" value="" onChange={() => undefined} options={make(10)} />
        </DialogContent>
      </Dialog>,
    )
    await press('ArrowDown')
    await press('Escape')
    expect(input().getAttribute('aria-expanded')).toBe('false')
    expect(closed).not.toHaveBeenCalled()
    await press('Escape')
    expect(closed).toHaveBeenCalledWith(false)
  })
})
