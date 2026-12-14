// Redondances de texte de l'accueil au téléphone (0.5.4, propriétaire, 29/11 ;
// docs/etudes/design-0.7.md) : le titre d'un pli n'est pas répété par la carte qu'il contient,
// et une séance ne redit pas son projet quand son titre le nomme déjà.
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import { CardHeader, InFold } from '../components/ui/Card'
import { meetingProject } from '../domains/portfolio/BoardFold'

const html = (node: React.ReactElement) => renderToStaticMarkup(node)

describe('Accueil au téléphone : un seul titre, un seul projet (0.5.4)', () => {
  it('hors pli, la carte garde son titre et son compte', () => {
    expect(html(<CardHeader title="Mes prochaines séances" count={1} />)).toContain('Mes prochaines séances')
  })

  it('dans un pli, la carte ne répète pas le titre du pli', () => {
    const folded = (node: React.ReactElement) => html(<InFold.Provider value={true}>{node}</InFold.Provider>)
    expect(folded(<CardHeader title="Mes prochaines séances" count={1} />)).toBe('')
    // Les actions de la carte (filtre d'étiquettes) restent, le titre n'est plus qu'annoncé
    const withActions = folded(<CardHeader title="Mon travail" count={16} actions={<button type="button">Étiquettes</button>} />)
    expect(withActions).toContain('Étiquettes')
    expect(withActions).toMatch(/class="sr-only"[^>]*>Mon travail/)
  })

  it('une séance dont le titre nomme le projet ne le redit pas dessous', () => {
    expect(meetingProject({ title: 'Coproj · Messagerie et agendas', project: 'Messagerie et agendas' })).toBeNull()
    expect(meetingProject({ title: 'Comité de pilotage', project: 'Messagerie et agendas' })).toBe('Messagerie et agendas')
    expect(meetingProject({ title: 'Point', project: '' })).toBeNull()
  })
})
