import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import { GanttChart, type GanttProps } from './GanttChart'
import type { Task } from './schedule'
import type { ExtraKey } from './sheetColumns'

/**
 * « Simple sans options » (0.4.0, plan § 1) : sans toucher aux fonctions nouvelles, le Planning
 * reste celui de la 0.3.4 ; six colonnes au tableur, aucune barre de sélection, des liens
 * fin-début dessinés comme avant.
 */
const tasks: Task[] = [
  { id: 'a', name: 'Cadrage', start: 0, duration: 5, deps: [], progress: 40 },
  { id: 'b', name: 'Réalisation', start: 7, duration: 3, deps: ['a'] },
]

const render = (extra?: ExtraKey[], more: Partial<GanttProps> = {}) =>
  renderToStaticMarkup(
    createElement(GanttChart, {
      tasks,
      origin: Date.parse('2027-01-04T00:00:00Z'),
      onCommit: () => {},
      onError: () => {},
      scale: 'week',
      rowHeight: 36,
      showCritical: false,
      directionView: false,
      collapsed: new Set<string>(),
      onToggle: () => {},
      sheet: { peopleFor: () => [], ownerOf: () => ({ id: null, name: null }), extra },
      ...more,
    }),
  )

const columns = (html: string) => html.match(/Largeur de la colonne (?!des noms)/g)?.length ?? 0

describe('Planning simple sans options (0.4.0)', () => {
  it('garde les six colonnes du tableur, sans barre de sélection', () => {
    const html = render()
    expect(columns(html)).toBe(6)
    expect(html).not.toContain('role="toolbar"')
    expect(html).not.toContain('Début réel')
  })

  it('dessine un lien fin-début comme avant', () => {
    // De la fin de A (jour 5) au début de B (jour 7), à 10 px par jour en vue Semaine
    expect(render()).toContain('d="M50 ')
    expect(render()).toContain('H58 ')
  })

  it('ajoute une colonne choisie, mais pas celles de la référence sans référence figée', () => {
    expect(columns(render(['progress']))).toBe(7)
    expect(columns(render(['actualStart', 'gap']))).toBe(6)
    const withRef = tasks.map((t) => ({ ...t, refStart: t.start, refEnd: t.start + t.duration }))
    expect(columns(render(['actualStart', 'gap'], { tasks: withRef }))).toBe(8)
  })

  it('ne montre aucune colonne au téléphone', () => {
    expect(columns(render(['progress'], { compact: true }))).toBe(0)
  })
})
