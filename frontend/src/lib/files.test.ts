import { describe, expect, it } from 'vitest'

import { breadcrumb, childrenOf, folderPaths } from './files'

const folders = [
  { id: 'b', parent_id: null, name: 'Recette' },
  { id: 'a', parent_id: null, name: 'Cahier des charges' },
  { id: 'c', parent_id: 'b', name: 'Procès-verbaux' },
  { id: 'd', parent_id: 'c', name: 'Lot 2' },
]

describe('dossiers du projet', () => {
  it('liste les sous-dossiers directs, triés par nom', () => {
    expect(childrenOf(folders, null).map((f) => f.name)).toEqual(['Cahier des charges', 'Recette'])
    expect(childrenOf(folders, 'b').map((f) => f.id)).toEqual(['c'])
  })

  it('remonte le chemin jusqu’à la racine', () => {
    expect(breadcrumb(folders, 'd').map((f) => f.id)).toEqual(['b', 'c', 'd'])
    expect(breadcrumb(folders, null)).toEqual([])
  })

  it('ne boucle pas sur un cycle', () => {
    const loop = [
      { id: 'x', parent_id: 'y', name: 'X' },
      { id: 'y', parent_id: 'x', name: 'Y' },
    ]
    expect(breadcrumb(loop, 'x').length).toBe(2)
  })

  it('donne le chemin lisible de chaque dossier, dans l’ordre de l’arbre', () => {
    expect(folderPaths(folders).map((p) => p.path)).toEqual(['Cahier des charges', 'Recette', 'Recette › Procès-verbaux', 'Recette › Procès-verbaux › Lot 2'])
  })
})
