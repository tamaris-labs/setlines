// @vitest-environment jsdom
// Retour du 05/12 (téléphone, profil Lucas Perret) : « Y aller » de « Mettre à jour ma tâche » ne
// faisait rien, le lien menant au tableau de bord déjà affiché
import { afterEach, describe, expect, it, vi } from 'vitest'

import { followStep } from './stepLink'

afterEach(() => {
  document.body.innerHTML = ''
})

describe('followStep', () => {
  it('un autre écran : la navigation se fait par le lien', () => {
    expect(followStep('#/planning', '#/tableau-de-bord')).toBe('navigate')
    expect(followStep('#/tableau-de-bord?carte=my_work', '#/aide')).toBe('navigate')
  })

  it('le même écran : il défile jusqu’à la carte visée', () => {
    const card = document.createElement('div')
    card.id = 'carte-my_work'
    const scroll = vi.fn()
    card.scrollIntoView = scroll
    document.body.append(card)
    expect(followStep('#/tableau-de-bord?carte=my_work', '#/tableau-de-bord')).toBe('scrolled')
    expect(scroll).toHaveBeenCalled()
  })

  it('le même écran sans carte à montrer : il le dit au lieu de ne rien faire', () => {
    expect(followStep('#/tableau-de-bord?carte=my_work', '#/tableau-de-bord?vue=day')).toBe('here')
    expect(followStep('#/tableau-de-bord', '#/tableau-de-bord')).toBe('here')
  })
})
