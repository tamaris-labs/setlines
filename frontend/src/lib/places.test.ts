// @vitest-environment jsdom
import { describe, expect, it } from 'vitest'

import { clearRecents, favoritePlace, pushRecent, readableIds, readableRecents, readRecents, rememberRecent, setRecentsOwner, viewHref, viewLabel, viewOfPage } from './places'

const id = '11111111-1111-1111-1111-111111111111'

describe('vues d’un projet', () => {
  it('nomme l’onglet Risques quand il ne montre que les risques (taille Équipe)', () => {
    expect(viewLabel('gouvernance', 'waterfall')).toBe('Gouvernance')
    expect(viewLabel('gouvernance', 'waterfall', false, true)).toBe('Risques')
  })
  it('nomme la vue de travail selon la méthode', () => {
    expect(viewLabel('travail', 'scrum')).toBe('Sprints')
    expect(viewLabel('travail', 'waterfall')).toBe('Lots')
    expect(viewLabel('travail', 'kanban')).toBe('Kanban')
    expect(viewLabel('travail', 'scrum', true)).toBe('Kanban')
    expect(viewLabel('planning', 'scrum')).toBe('Frise')
  })

  it('donne l’adresse de chaque vue', () => {
    expect(viewHref(id, 'travail', 'waterfall')).toBe(`#/projets/${id}/lots`)
    expect(viewHref(id, 'gouvernance', 'kanban')).toBe(`#/projets/${id}?onglet=gouvernance`)
  })

  it('retrouve la vue depuis la page', () => {
    expect(viewOfPage('project-agile')).toBe('travail')
    expect(viewOfPage('project', 'echanges')).toBe('echanges')
    expect(viewOfPage('project', 'risques')).toBe('gouvernance')
    expect(viewOfPage('project', 'instances')).toBe('gouvernance')
    expect(viewOfPage('project', 'arbitrages')).toBe('gouvernance')
    expect(viewOfPage('project')).toBe('synthese')
    expect(viewOfPage('peak')).toBeNull()
  })
})

describe('favoris et récents', () => {
  it('affiche un favori de projet ou d’écran global', () => {
    expect(favoritePlace({ project_id: id, project: 'Wi-Fi', method: 'waterfall', view: 'travail' })).toMatchObject({ label: 'Lots', detail: 'Wi-Fi' })
    expect(favoritePlace({ project_id: null, project: null, method: null, view: 'peak' })?.href).toBe('#/peak')
    expect(favoritePlace({ project_id: null, project: null, method: null, view: 'inconnu' })).toBeNull()
    expect(favoritePlace({ project_id: null, project: null, method: null, view: 'map', name: 'Par thème', query: 'l=theme&e=method' })).toMatchObject({
      href: '#/carte?l=theme&e=method',
      label: 'Par thème',
    })
  })

  it('garde les cinq derniers écrans, sans doublon', () => {
    let list = [] as { key: string; href: string; label: string }[]
    for (const k of ['a', 'b', 'c', 'a', 'd', 'e', 'f']) list = pushRecent(list, { key: k, href: `#/${k}`, label: k })
    expect(list.map((p) => p.key)).toEqual(['f', 'e', 'd', 'a', 'c'])
  })

  it('ne montre que les projets encore lisibles, sous-projets compris (ajout 1.0.8)', () => {
    const child = '22222222-2222-2222-2222-222222222222'
    const gone = '33333333-3333-3333-3333-333333333333'
    const list = [
      { key: `${id}:synthese`, href: `#/projets/${id}`, label: 'Synthèse', detail: 'Wi-Fi' },
      { key: `${child}:synthese`, href: `#/projets/${child}`, label: 'Synthèse', detail: 'Sous-projet' },
      { key: `${gone}:synthese`, href: `#/projets/${gone}`, label: 'Synthèse', detail: 'Projet confidentiel' },
      { key: 'peak', href: '#/peak', label: 'Arbitrage' },
    ]
    const readable = readableIds([{ id, children: [{ id: child, children: [] }] }])
    expect(readableRecents(list, readable).map((p) => p.detail ?? p.key)).toEqual(['Wi-Fi', 'Sous-projet', 'peak'])
    // Liste des projets pas encore connue : aucun projet, même un instant (1.0.9) ; les écrans restent
    expect(readableRecents(list, null).map((p) => p.key)).toEqual(['peak'])
  })
})

describe('récents propres à chaque personne (1.0.9)', () => {
  const audit = { key: `${id}:synthese`, href: `#/projets/${id}`, label: 'Synthèse', detail: 'Audit énergétique' }

  it('ne montre jamais les récents de la personne précédente du même navigateur', () => {
    localStorage.clear()
    setRecentsOwner('org:nathalie')
    rememberRecent(audit)
    expect(readRecents().map((p) => p.detail)).toEqual(['Audit énergétique'])
    // Pierre se connecte ensuite sur le même navigateur, sans déconnexion propre de Nathalie
    setRecentsOwner('org:pierre')
    expect(readRecents()).toEqual([])
    // Plus de clé commune au navigateur
    expect(localStorage.getItem('setline-recents')).toBeNull()
  })

  it('efface les récents d’une autre personne restés sans déconnexion (connexion unique, session expirée)', () => {
    localStorage.clear()
    setRecentsOwner('org:nathalie')
    rememberRecent(audit)
    // Pas de switchSession : la page se recharge sur la session de Pierre
    setRecentsOwner('org:pierre')
    expect(JSON.stringify({ ...localStorage })).not.toContain('Audit énergétique')
    setRecentsOwner('org:pierre')
    rememberRecent(audit)
    setRecentsOwner('org:pierre')
    expect(readRecents()).toHaveLength(1)
  })

  it('sans personne connue, rien n’est lu ni écrit', () => {
    localStorage.clear()
    setRecentsOwner(null)
    rememberRecent(audit)
    expect(readRecents()).toEqual([])
    expect(JSON.stringify({ ...localStorage })).not.toContain('Audit énergétique')
  })

  it('oublie les récents de toutes les personnes, ancienne clé commune comprise', () => {
    localStorage.clear()
    localStorage.setItem('setline-recents', JSON.stringify([audit]))
    setRecentsOwner('org:nathalie')
    rememberRecent(audit)
    localStorage.setItem('setlines.recent.owner', JSON.stringify(['u1']))
    clearRecents()
    expect(JSON.stringify({ ...localStorage })).not.toContain('Audit énergétique')
    expect(localStorage.getItem('setlines.recent.owner')).toBeNull()
  })
})
