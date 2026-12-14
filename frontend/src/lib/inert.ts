/**
 * RGAA 12.8 (grille de la 0.9.1, daté en 0.9.2) : un panneau qui couvre tout l'écran rend inerte
 * ce qu'il cache, pour que Tab et le lecteur d'écran n'atteignent plus le contenu derrière.
 * Seuls les frères du panneau sont touchés : les fenêtres ouvertes depuis lui (portails Radix sous
 * `body`) restent atteignables. Un frère monté après l'ouverture devient inerte à son tour (0.9.2,
 * mineur du panel). Renvoie de quoi rendre l'état d'avant.
 */
export function inertSiblings(panel: HTMLElement, keep: (el: HTMLElement) => boolean = () => false): () => void {
  const parent = panel.parentElement
  if (!parent) return () => undefined
  const hidden = new Set<HTMLElement>()
  const hide = (c: Element) => {
    if (c instanceof HTMLElement && c !== panel && !c.hasAttribute('inert') && !keep(c)) {
      c.setAttribute('inert', '')
      hidden.add(c)
    }
  }
  Array.from(parent.children).forEach(hide)
  const observer = typeof MutationObserver === 'undefined' ? null : new MutationObserver((records) => {
    for (const r of records) r.addedNodes.forEach((n) => n instanceof Element && n.parentElement === parent && hide(n))
  })
  observer?.observe(parent, { childList: true })
  return () => {
    observer?.disconnect()
    for (const el of hidden) el.removeAttribute('inert')
  }
}
