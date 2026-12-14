/**
 * Coller plusieurs lignes (courriel, compte rendu, tableur) pour créer autant de tâches (lot BC).
 * L'indentation (tabulation, deux espaces ou plus, puce décalée) fait une sous-tâche de la ligne
 * du dessus. Un seul niveau : au-delà, on reste sous-tâche. Module pur.
 */
export type Line = { title: string; depth: 0 | 1 }

const BULLET = /^(?:[-*•–·]|\d+[.)]|\[[ xX]?\])\s+/

export function parseLines(text: string): Line[] {
  const out: Line[] = []
  for (const raw of text.replace(/\r\n?/g, '\n').split('\n')) {
    if (!raw.trim()) continue
    const indent = /^(\t+| {2,})/.test(raw)
    const title = raw.trim().replace(BULLET, '').trim().slice(0, 300)
    if (!title) continue
    out.push({ title, depth: indent && out.length > 0 ? 1 : 0 })
  }
  return out
}

/** Vrai si le texte collé mérite l'aperçu « créer N tâches » (plus d'une ligne). */
export const isMultiline = (text: string) => parseLines(text).length > 1
