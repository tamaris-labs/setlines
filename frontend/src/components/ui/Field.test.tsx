// @vitest-environment jsdom
// Champs (0.7.1, lot 3) : erreur sous le champ, case, choix exclusif au clavier, zone de texte.
import { act, useState, type ReactNode } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, describe, expect, it } from 'vitest'

import { Checkbox, Field, Input, RadioGroup, Textarea } from './Field'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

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

afterEach(() => {
  act(() => root?.unmount())
  box?.remove()
})

describe('champs', () => {
  it('l’erreur remplace l’aide, reliée au champ, et le marque invalide', async () => {
    await show(
      <Field label="Échéance" hint="Facultatif" error="Date invalide">
        {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} />}
      </Field>,
    )
    const input = document.querySelector('input')!
    expect(input.getAttribute('aria-invalid')).toBe('true')
    expect(document.getElementById(input.getAttribute('aria-describedby')!)?.textContent).toBe('Date invalide')
    expect(document.body.textContent).not.toContain('Facultatif')
    expect(document.querySelector('label')?.htmlFor).toBe(input.id)
  })

  it('les deux arguments d’avant suffisent toujours', async () => {
    await show(<Field label="Nom">{(id) => <Input id={id} />}</Field>)
    expect(document.querySelector('input')?.hasAttribute('aria-invalid')).toBe(false)
  })

  it('case à cocher : libellé cliquable', async () => {
    function Box() {
      const [on, setOn] = useState(false)
      return <Checkbox label="Créer encore" checked={on} onChange={setOn} />
    }
    await show(<Box />)
    act(() => document.querySelector('label')!.click())
    expect((document.querySelector('input') as HTMLInputElement).checked).toBe(true)
  })

  it('choix exclusif : un fieldset nommé, les flèches changent l’option', async () => {
    function Group() {
      const [v, setV] = useState<'a' | 'b' | 'c'>('a')
      return <RadioGroup label="Modèle" value={v} onChange={setV} options={[{ value: 'a', label: 'Par phases' }, { value: 'b', label: 'Kanban' }, { value: 'c', label: 'Scrum' }]} />
    }
    await show(<Group />)
    expect(document.querySelector('legend')?.textContent).toBe('Modèle')
    const fieldset = document.querySelector('fieldset')!
    act(() => {
      fieldset.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true }))
    })
    expect((document.querySelector('input[value="b"]') as HTMLInputElement).checked).toBe(true)
    for (let i = 0; i < 2; i++) {
      act(() => {
        fieldset.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowUp', bubbles: true }))
      })
    }
    expect((document.querySelector('input[value="c"]') as HTMLInputElement).checked).toBe(true)
  })

  it('zone de texte : trois lignes au moins', async () => {
    await show(<Textarea aria-label="Détail" />)
    expect(document.querySelector('textarea')?.rows).toBe(3)
  })
})
