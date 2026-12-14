/**
 * Plan pluriannuel au téléphone (0.3.1, lot 3) : un bloc par exercice, une ligne par projet,
 * à la place de la frise. Un projet figure dans l'exercice où il se termine (où il livre) ; sans
 * date, il va dans un dernier bloc « Dates à fixer ». Module pur.
 */
import type { PlanRow, Section } from './plan'

export interface YearBlock {
  /** Exercice (année), ou null pour les projets sans date */
  year: number | null
  rows: { row: PlanRow; section: Section['key'] }[]
}

export function yearBlocks(sections: Section[]): YearBlock[] {
  const blocks = new Map<number | null, YearBlock>()
  for (const section of sections)
    for (const group of section.groups)
      for (const row of group.rows) {
        const date = row.end ?? row.start
        const year = date ? Number(date.slice(0, 4)) : null
        const block = blocks.get(year) ?? { year, rows: [] }
        block.rows.push({ row, section: section.key })
        blocks.set(year, block)
      }
  return [...blocks.values()].sort((a, b) => (a.year ?? Infinity) - (b.year ?? Infinity))
}
