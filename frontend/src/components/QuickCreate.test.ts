import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import { chosenProject, ProjectChoice } from './QuickCreate'

/**
 * Saisie rapide (0.4.0, `docs/etudes/telephone-action-et-listes.md` § 2) : hors d'un écran de
 * projet, aucun projet n'est choisi d'office ; la tâche partait dans le premier projet modifiable.
 */
const editable = [
  { id: 'a', name: 'Voirie', method: 'waterfall' as const },
  { id: 'b', name: 'Écoles', method: 'kanban' as const },
]

describe('saisie rapide : le projet', () => {
  it("hors d'un projet, rien n'est choisi d'office", () => {
    expect(chosenProject('', undefined, editable)).toBe('')
    // Un choix déjà fait dans la fenêtre est gardé
    expect(chosenProject('b', undefined, editable)).toBe('b')
  })
  it("dans un écran de projet, ce projet reste proposé (s'il est modifiable)", () => {
    expect(chosenProject('', 'b', editable)).toBe('b')
    expect(chosenProject('a', 'z', editable)).toBe('')
  })
  it('affiche « Choisir un projet » tant que rien n’est choisi', () => {
    const html = renderToStaticMarkup(createElement(ProjectChoice, { pid: '', editable, onChange: () => {} }))
    expect(html).toContain('Choisir un projet')
    expect(html).not.toMatch(/<option[^>]*selected[^>]*value="a"|<option[^>]*value="a"[^>]*selected/)
  })
})
