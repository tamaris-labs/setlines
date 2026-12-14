// Focus rendu à la fermeture d'une fenêtre (0.7.4, essais au téléphone de la 0.7.3) : au bouton
// d'origine s'il est encore là, sinon au contenu de l'écran plutôt qu'au haut de la page.
// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it } from 'vitest'

import { useFocusOrigin } from './focusOrigin'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let close: ((e: Event) => void) | null = null
function Probe() {
  close = useFocusOrigin()
  return null
}

const mount = async () => {
  document.body.innerHTML = '<main id="contenu" tabindex="-1"><button id="ligne">Tâche</button></main><div id="racine"></div>'
  document.getElementById('ligne')!.focus()
  const root = createRoot(document.getElementById('racine')!)
  await act(async () => root.render(<Probe />))
  return root
}

afterEach(() => {
  document.body.innerHTML = ''
  close = null
})

describe('focus rendu à la fermeture', () => {
  it('au bouton d’origine quand il est encore là', async () => {
    const root = await mount()
    const e = new Event('close', { cancelable: true })
    close!(e)
    expect(document.activeElement?.id).toBe('ligne')
    expect(e.defaultPrevented).toBe(true)
    root.unmount()
  })

  it('au contenu de l’écran quand la ligne d’origine a disparu', async () => {
    const root = await mount()
    document.getElementById('ligne')!.remove()
    const e = new Event('close', { cancelable: true })
    close!(e)
    expect(document.activeElement?.id).toBe('contenu')
    expect(e.defaultPrevented).toBe(true)
    root.unmount()
  })
})
