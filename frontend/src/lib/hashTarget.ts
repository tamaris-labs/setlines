import { useEffect } from 'react'
import { scrollBehavior } from './motion'

/**
 * Lot SJ (rc.19) : une adresse peut désigner un élément précis dans un écran — un message, une
 * action, une décision, un arbitrage (`?message=…`, `?action=…`). L'écran s'ouvre, puis l'élément
 * marqué `data-target="<type>-<id>"` défile jusqu'à la vue, prend le focus et s'éclaire un instant.
 * Les fiches (`?tache=`, `?story=`) gardent leur propre ouverture.
 */
// « tache » : seulement là où une tâche ne s'ouvre pas en fiche (livraison de la frise Scrum)
// « risque » (E33) : la ligne du risque dans l'onglet Gouvernance
const TARGET_PARAMS = ['message', 'action', 'decision', 'arbitrage', 'sprint', 'tache', 'risque'] as const

/** Les cibles demandées par l'adresse, dans l'ordre de `TARGET_PARAMS`. */
export function targetsOf(hash: string): string[] {
  const params = new URLSearchParams(hash.split('?')[1] ?? '')
  return TARGET_PARAMS.flatMap((p) => {
    const id = params.get(p)
    return id && /^[0-9a-f-]{8,64}$/i.test(id) ? [`${p}-${id}`] : []
  })
}

/**
 * Lot SG (rc.21.1) : l'onglet intérieur d'un panneau qui montre l'élément désigné. Sans lui,
 * l'élément n'est pas rendu et le lien ne mène qu'au panneau (« élément replié »).
 */
export function innerTabFor<T extends string>(hash: string, tabs: Partial<Record<(typeof TARGET_PARAMS)[number], T>>, fallback: T): T {
  for (const t of targetsOf(hash)) {
    const kind = t.slice(0, t.indexOf('-')) as (typeof TARGET_PARAMS)[number]
    if (tabs[kind]) return tabs[kind] as T
  }
  return fallback
}

/** Attribut à poser sur l'élément d'une liste pour qu'une adresse puisse le désigner. */
export const target = (kind: (typeof TARGET_PARAMS)[number], id: string) => ({ 'data-target': `${kind}-${id}`, tabIndex: -1 })

/**
 * Fait défiler un élément jusqu'à la vue, lui donne le focus et l'éclaire un instant. Un élément
 * replié (`<details>` ou ancêtre `aria-expanded="false"`) se déplie d'abord (lot SG, rc.21.1).
 */
export function reveal(el: HTMLElement) {
  for (let p: HTMLElement | null = el; p; p = p.parentElement) {
    if (p instanceof HTMLDetailsElement && !p.open) p.open = true
  }
  el.dispatchEvent(new CustomEvent('sl-reveal', { bubbles: true }))
  if (!el.hasAttribute('tabindex')) el.tabIndex = -1
  el.scrollIntoView({ block: 'center', behavior: scrollBehavior() })
  el.focus({ preventScroll: true })
  el.classList.add('sl-target')
  window.setTimeout(() => el.classList.remove('sl-target'), 2600)
}

/**
 * Lot SA (rc.21.1) : aller à une carte d'un même écran sans toucher à l'adresse. Un lien
 * `#console-contacts` passerait par le routeur (`#/…`) et ramènerait à l'accueil.
 * Renvoie faux si l'élément n'existe pas.
 */
export function revealId(id: string): boolean {
  const el = document.getElementById(id)
  if (!el) return false
  reveal(el)
  return true
}

/** À monter une fois (coquille) : suit l'adresse et met en évidence l'élément désigné. */
export function useHashTarget() {
  useEffect(() => {
    let timer = 0
    const seek = () => {
      window.clearInterval(timer)
      const wanted = targetsOf(window.location.hash)
      if (!wanted.length) return
      let tries = 0
      // L'élément arrive avec les données de l'écran : on le cherche quelques secondes
      timer = window.setInterval(() => {
        tries += 1
        const el = wanted.map((w) => document.querySelector<HTMLElement>(`[data-target="${w}"]`)).find(Boolean)
        if (el) {
          window.clearInterval(timer)
          reveal(el)
        } else if (tries > 40) window.clearInterval(timer)
      }, 100)
    }
    seek()
    window.addEventListener('hashchange', seek)
    return () => {
      window.clearInterval(timer)
      window.removeEventListener('hashchange', seek)
    }
  }, [])
}
