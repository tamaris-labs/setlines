// @vitest-environment jsdom
// Coque des fenêtres de saisie (0.7.1, lot 1) : envoi attendu, erreurs sous les champs, garde de
// fermeture, focus. La garde passe par ConfirmHost, monté ici comme dans le cadre.
import { act, useState, type ReactNode } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { stubBrowser } from '../../test/renderScreen'
import { ConfirmHost } from './confirm'
import { Field, Input } from './Field'
import { FormShell, FormValue, type FormShellProps } from './FormShell'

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

const flush = () => act(async () => {
  await new Promise((r) => setTimeout(r, 0))
})

const byText = (text: string) => [...document.querySelectorAll('button')].find((b) => b.textContent?.trim() === text) as HTMLButtonElement | undefined
const label = () => document.querySelector('input[name="label"]') as HTMLInputElement

async function typeIn(el: HTMLInputElement, text: string) {
  await act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(el, text)
    el.dispatchEvent(new Event('input', { bubbles: true }))
  })
}

async function submit() {
  await act(async () => {
    document.querySelector('form')!.requestSubmit()
  })
  await flush()
}

async function click(el: Element | undefined | null) {
  await act(async () => {
    ;(el as HTMLElement).click()
  })
  await flush()
}

function Risk(props: Partial<FormShellProps> & { onClose: () => void }) {
  const [value, setValue] = useState('')
  return (
    <>
      <ConfirmHost />
      <FormShell
        variant="side"
        title="Nouveau risque"
        submitLabel="Créer le risque"
        validate={() => (value.trim() ? [] : [{ field: 'label', text: 'Le libellé est à renseigner' }])}
        onSubmit={() => Promise.resolve()}
        {...props}
      >
        <Field name="label" label="Libellé" required>
          {(id, hint, invalid) => <Input id={id} name="label" aria-describedby={hint} aria-invalid={invalid} value={value} onChange={(e) => setValue(e.target.value)} />}
        </Field>
        <Field name="owner_id" label="Porteur">
          {(id, hint, invalid) => <Input id={id} name="owner_id" aria-describedby={hint} aria-invalid={invalid} />}
        </Field>
      </FormShell>
    </>
  )
}

beforeEach(() => stubBrowser(false))
afterEach(() => {
  act(() => root?.unmount())
  box?.remove()
  root = null
  document.body.innerHTML = ''
})

describe('coque des fenêtres', () => {
  it('a un titre, un corps, un pied, et le bouton plein actif même formulaire incomplet', async () => {
    await show(<Risk onClose={() => undefined} />)
    const dialog = document.querySelector('[role="dialog"]')!
    expect(dialog.getAttribute('data-form-shell')).toBe('side')
    expect(dialog.querySelector('h2')?.textContent).toBe('Nouveau risque')
    const plein = byText('Créer le risque')!
    expect(plein.type).toBe('submit')
    expect(plein.disabled).toBe(false)
    expect(byText('Annuler')).toBeDefined()
  })

  it('donne le focus au premier champ à l’ordinateur, au titre au téléphone', async () => {
    await show(<Risk onClose={() => undefined} />)
    expect(document.activeElement).toBe(label())
    act(() => root?.unmount())
    document.body.innerHTML = ''
    stubBrowser(true)
    await show(<Risk onClose={() => undefined} />)
    expect(document.activeElement?.tagName).toBe('H2')
  })

  it('montre l’erreur de l’écran sous son champ, focus dessus, rien n’est envoyé', async () => {
    const send = vi.fn(() => Promise.resolve())
    await show(<Risk onClose={() => undefined} onSubmit={send} />)
    await submit()
    expect(send).not.toHaveBeenCalled()
    expect(label().getAttribute('aria-invalid')).toBe('true')
    expect(document.getElementById(label().getAttribute('aria-describedby')!)?.textContent).toBe('Le libellé est à renseigner')
    expect(document.activeElement).toBe(label())
    expect(document.querySelector('[aria-live="polite"]')?.textContent).toBe('1 champ à corriger')
  })

  it('reste ouverte sur un refus du serveur, l’erreur sous le champ désigné et le reste au bandeau', async () => {
    const onClose = vi.fn()
    const refusal = Object.assign(new Error('Refusé'), { issues: [{ field: 'owner_id', text: 'choix invalide' }, { field: 'budget', text: 'nombre attendu' }] })
    await show(<Risk onClose={onClose} onSubmit={() => Promise.reject(refusal)} />)
    await typeIn(label(), 'Retard du fournisseur')
    await submit()
    expect(onClose).not.toHaveBeenCalled()
    const owner = document.querySelector('input[name="owner_id"]') as HTMLInputElement
    expect(document.getElementById(owner.getAttribute('aria-describedby')!)?.textContent).toBe('Choix invalide')
    expect(document.querySelector('[role="alert"]')?.textContent).toContain('nombre attendu')
    expect(document.activeElement).toBe(owner)
  })

  it('ferme après le succès et appelle onDone', async () => {
    const onDone = vi.fn()
    const onClose = vi.fn()
    await show(<Risk onClose={onClose} onDone={onDone} />)
    await typeIn(label(), 'Retard')
    await submit()
    expect(onDone).toHaveBeenCalledOnce()
    expect(onClose).not.toHaveBeenCalled()
  })

  it('montre l’envoi en cours et attend sa fin pour fermer', async () => {
    let resolve: () => void = () => undefined
    const onClose = vi.fn()
    await show(<Risk onClose={onClose} onSubmit={() => new Promise<void>((r) => (resolve = r))} />)
    await typeIn(label(), 'Retard')
    await submit()
    const plein = byText('Créer le risque')!
    expect(plein.getAttribute('aria-busy')).toBe('true')
    await click(byText('Annuler'))
    expect(onClose).not.toHaveBeenCalled()
    await act(async () => resolve())
    await flush()
    expect(onClose).toHaveBeenCalledOnce()
  })

  it('ferme sans question quand rien n’a été saisi', async () => {
    const onClose = vi.fn()
    await show(<Risk onClose={onClose} />)
    await click(byText('Annuler'))
    expect(onClose).toHaveBeenCalledOnce()
  })

  it('demande « Abandonner la saisie ? » quand la saisie a changé ; « Garder » la garde et prend le focus', async () => {
    const onClose = vi.fn()
    await show(<Risk onClose={onClose} />)
    await typeIn(label(), 'Retard')
    await click(byText('Annuler'))
    expect(document.body.textContent).toContain('Abandonner la saisie ?')
    expect(document.activeElement?.textContent).toBe('Garder')
    await click(byText('Garder'))
    expect(onClose).not.toHaveBeenCalled()
    expect(label().value).toBe('Retard')
    await click(document.querySelector('button[aria-label="Fermer"]'))
    await click(byText('Abandonner la saisie'))
    expect(onClose).toHaveBeenCalledOnce()
  })

  it('passe Échap par la même garde', async () => {
    const onClose = vi.fn()
    await show(<Risk onClose={onClose} />)
    await typeIn(label(), 'Retard')
    await act(async () => {
      document.activeElement!.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    })
    await flush()
    expect(onClose).not.toHaveBeenCalled()
    expect(document.body.textContent).toContain('Abandonner la saisie ?')
  })

  it('en lecture seule : pas de bouton plein, « Fermer » au pied', async () => {
    await show(
      <FormShell variant="center" title="Risque" onClose={() => undefined} readOnly>
        <FormValue label="Porteur" value="" />
      </FormShell>,
    )
    expect(byText('Fermer')).toBeDefined()
    expect(document.querySelector('button[type="submit"]')).toBeNull()
    expect(document.body.textContent).toContain('—')
  })

  it('variante page : dans l’écran, sans voile ni croix', async () => {
    await show(
      <FormShell variant="page" title="Nouveau projet" submitLabel="Créer le projet" onClose={() => undefined} onSubmit={() => Promise.resolve()}>
        <p>corps</p>
      </FormShell>,
    )
    expect(document.querySelector('[role="dialog"]')).toBeNull()
    expect(document.querySelector('button[aria-label="Fermer"]')).toBeNull()
    expect(byText('Créer le projet')?.type).toBe('submit')
  })

  // Relecture de la 0.7.1 : une fenêtre gardée montée repart vierge, et une action d'appoint qui
  // enregistre ne part pas en même temps que le bouton plein
  it('repart vierge à la réouverture d’une fenêtre gardée montée', async () => {
    function Toggle() {
      const [open, setOpen] = useState(true)
      return (
        <>
          <button type="button" onClick={() => setOpen(true)}>Rouvrir</button>
          <Risk open={open} onClose={() => setOpen(false)} />
        </>
      )
    }
    await show(<Toggle />)
    await submit()
    expect(label().getAttribute('aria-invalid')).toBe('true')
    await act(async () => {
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    })
    await flush()
    expect(document.querySelector('[role="dialog"]')).toBeNull()
    await click(byText('Rouvrir'))
    expect(label().getAttribute('aria-invalid')).not.toBe('true')
    expect(document.querySelector('[aria-live="polite"]')?.textContent).toBe('')
  })

  it('retient l’action d’appoint pendant l’envoi, et le bouton plein pendant l’action d’appoint', async () => {
    const other = vi.fn()
    let release: () => void = () => undefined
    const send = vi.fn(() => new Promise<void>((r) => { release = r }))
    await show(<Risk onClose={() => undefined} onSubmit={send} extra={<button type="button" onClick={other}>Renvoyer</button>} />)
    await typeIn(label(), 'Retard')
    await submit()
    await click(byText('Renvoyer'))
    expect(other).not.toHaveBeenCalled()
    await act(async () => release())
    await flush()
    act(() => root?.unmount())
    document.body.innerHTML = ''
    const held = vi.fn(() => Promise.resolve())
    await show(<Risk onClose={() => undefined} onSubmit={held} pending />)
    await typeIn(label(), 'Retard')
    await submit()
    expect(held).not.toHaveBeenCalled()
    expect(byText('Créer le risque')?.getAttribute('aria-busy')).toBe('true')
  })
})
