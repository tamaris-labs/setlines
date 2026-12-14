import { describe, expect, it } from 'vitest'

import { templateExample, templateProblem, whyText } from './exchanges'

describe('modèle de lien de l’outil délégué', () => {
  it('accepte un lien https avec les trois variables', () => {
    expect(templateProblem('https://chat.exemple.fr/new?to={emails}&t={topic}&u={url}')).toBeNull()
    for (const example of Object.values(templateExample)) expect(templateProblem(example)).toBeNull()
  })

  it('refuse ce qui n’est pas un simple lien https', () => {
    for (const bad of [
      '',
      'javascript:alert(1)',
      'http://chat.exemple.fr/{emails}',
      'https://chat.exemple.fr/x?u=javascript:alert(1)',
      'https://chat.exemple.fr/{inconnu}',
      'https://{url}/x',
      'https://jean@chat.exemple.fr/',
      'https://chat.exemple.fr/a b',
      'data:text/html,x',
    ])
      expect(templateProblem(bad), bad).not.toBeNull()
  })
})

describe('Mes échanges', () => {
  it('dit pourquoi le fil est là', () => {
    expect(whyText(['wrote', 'mentioned'])).toBe('Vous avez écrit · vous êtes mentionné·e')
    expect(whyText(['followed'])).toBe('Vous suivez')
    expect(whyText([])).toBe('')
  })
})
