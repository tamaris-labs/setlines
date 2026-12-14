/**
 * Placement des étiquettes de jalons sur une frise (plan pluriannuel, #149) : deux jalons proches
 * (« Mi-mandat » et « Élections municipales ») se chevauchaient sur une seule ligne. Chaque
 * étiquette garde sa position ; quand elle chevaucherait une étiquette déjà posée, elle descend
 * d'un rang. La largeur d'une étiquette est estimée d'après son nombre de caractères.
 */

export interface LabelInput {
  key: string
  /** Position sur la frise, de 0 (début) à 1 (fin). */
  at: number
  text: string
}

export interface PlacedLabel {
  key: string
  at: number
  /** Rang, 0 pour le premier. */
  row: number
  /** `start` : l'étiquette part du jalon vers la droite ; `end` : elle s'arrête au jalon (fin de frise). */
  anchor: 'start' | 'end'
}

export interface LabelLayout {
  labels: PlacedLabel[]
  rows: number
}

export interface LabelOptions {
  /** Largeur moyenne d'un caractère, en pixels. */
  charPx?: number
  /** Largeur du losange et de son espace. */
  markPx?: number
  /** Espace minimal entre deux étiquettes d'un même rang. */
  gapPx?: number
  /** Au-delà de cette position, l'étiquette s'aligne à gauche du jalon pour ne pas sortir. */
  flipAfter?: number
}

/** Largeur estimée d'une étiquette (losange compris). */
export function labelWidth(text: string, { charPx = 7, markPx = 14 }: LabelOptions = {}): number {
  return markPx + [...text].length * charPx
}

/** Répartit les étiquettes en rangs pour qu'aucune ne chevauche sa voisine sur une frise de `trackPx` pixels. */
export function placeLabels(items: readonly LabelInput[], trackPx: number, options: LabelOptions = {}): LabelLayout {
  const { gapPx = 8, flipAfter = 0.85 } = options
  const sorted = [...items].sort((a, b) => a.at - b.at || a.key.localeCompare(b.key))
  // Fin occupée (en pixels) de chaque rang
  const ends: number[] = []
  const labels: PlacedLabel[] = []
  for (const item of sorted) {
    const width = labelWidth(item.text, options)
    const x = item.at * trackPx
    const anchor = item.at > flipAfter ? 'end' : 'start'
    const from = anchor === 'start' ? x - 4 : x - width
    const to = anchor === 'start' ? x - 4 + width : x
    let row = ends.findIndex((end) => end + gapPx <= from)
    if (row === -1) {
      row = ends.length
      ends.push(to)
    } else ends[row] = to
    labels.push({ key: item.key, at: item.at, row, anchor })
  }
  return { labels, rows: Math.max(1, ends.length) }
}
