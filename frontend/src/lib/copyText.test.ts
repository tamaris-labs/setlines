import { describe, expect, it, vi } from 'vitest'

import { copyText } from './copyText'

/** Document minimal : un champ texte que l'on sélectionne puis copie (repli hors https). */
function fakeDocument(copies: boolean) {
  const field = { value: '', style: {} as Record<string, string>, setAttribute: vi.fn(), select: vi.fn(), remove: vi.fn() }
  const doc = {
    createElement: vi.fn(() => field),
    body: { appendChild: vi.fn() },
    execCommand: vi.fn(() => copies),
  }
  return { doc, field }
}

describe('copier un lien (audit 0.1.10, A3)', () => {
  it('passe par le presse-papiers en https', async () => {
    const writeText = vi.fn(() => Promise.resolve())
    const { doc } = fakeDocument(true)
    await expect(copyText('https://x/#/p', { clipboard: { writeText }, doc })).resolves.toBe(true)
    expect(writeText).toHaveBeenCalledWith('https://x/#/p')
    expect(doc.execCommand).not.toHaveBeenCalled()
  })

  it('se replie sur un champ sélectionné quand le presse-papiers manque (http)', async () => {
    const { doc, field } = fakeDocument(true)
    await expect(copyText('http://x/#/p', { clipboard: undefined, doc })).resolves.toBe(true)
    expect(field.value).toBe('http://x/#/p')
    expect(field.select).toHaveBeenCalled()
    expect(doc.execCommand).toHaveBeenCalledWith('copy')
    expect(field.remove).toHaveBeenCalled()
  })

  it('se replie aussi quand le presse-papiers refuse, et dit false si tout échoue', async () => {
    const writeText = vi.fn(() => Promise.reject(new Error('refusé')))
    const { doc } = fakeDocument(false)
    await expect(copyText('t', { clipboard: { writeText }, doc })).resolves.toBe(false)
    expect(doc.execCommand).toHaveBeenCalledWith('copy')
  })
})
