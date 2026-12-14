import { describe, expect, it } from 'vitest'

import { EN } from './locales/en'

/**
 * Projet confidentiel vu d'au-dessus (cahier des charges, 8 bis ; #301) : le pilote voit
 * combien, jamais quoi. Le serveur envoie le budget de la ligne masquée ; l'écran l'affiche, et
 * rien d'autre (ni nom, ni lien, ni météo, ni avancement, ni dates).
 */
const sources = import.meta.glob('../domains/*/*.tsx', { query: '?raw', import: 'default', eager: true }) as Record<string, string>
const source = (suffix: string) => Object.entries(sources).find(([path]) => path.endsWith('/' + suffix))?.[1] ?? ''

/** Corps d'une fonction de composant, jusqu'à la fonction suivante. */
const body = (text: string, name: string) => {
  const start = text.indexOf(`function ${name}(`)
  const next = text.indexOf('\nfunction ', start + 1)
  return start < 0 ? '' : text.slice(start, next < 0 ? undefined : next)
}

describe('ligne « Projet confidentiel » : combien, jamais quoi', () => {
  const row = body(source('PortfolioPage.tsx'), 'MaskedRow')

  it('la liste des projets affiche son budget', () => {
    expect(row).toContain('euros(totalBudget(project))')
    expect(row).toContain("tr('Visible par son équipe seulement ; le budget est compté dans les totaux')")
  })

  it('ni nom, ni lien, ni météo, ni avancement, ni dates', () => {
    for (const hidden of ['project.name', 'href', 'WeatherBadge', 'progress', 'start_date', 'end_date', 'objective', 'manager']) {
      expect(row).not.toContain(hidden)
    }
  })

  it('un programme montre le budget de son sous-projet masqué', () => {
    const page = source('ProjectPage.tsx')
    const masked = page.slice(page.indexOf('c.masked ? ('), page.indexOf(') : (', page.indexOf('c.masked ? (')))
    expect(masked).toContain('euros(c.budget_planned)')
    expect(masked).not.toContain('c.name')
  })

  it('la carte donne le budget prévu du projet masqué ouvert', () => {
    const focus = body(source('MapPage.tsx'), 'ProjectFocus')
    expect(focus.slice(0, focus.indexOf('const milestones'))).toContain('euros(project.budget_planned)')
  })

  it('les libellés sont traduits', () => {
    expect(EN['Visible par son équipe seulement ; le budget est compté dans les totaux']).toBeTruthy()
    expect(EN['Budget prévu : {euros}']).toBeTruthy()
  })
})
