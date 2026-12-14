// Paramètres du projet aérés (#498, retour du 30/11) : la fiche se range en groupes titrés,
// chacun sur ses lignes, au lieu de deux lignes serrées.
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import { SettingsGroup } from './SettingsGroup'

const html = renderToStaticMarkup(
  <>
    <SettingsGroup title="Identité">
      <span>Nom</span>
      <span>Visibilité</span>
    </SettingsGroup>
    <SettingsGroup title="Organisation">
      <span>Statut</span>
    </SettingsGroup>
  </>,
)

describe('groupes de la fiche du projet', () => {
  it('chaque groupe est une section nommée par son titre', () => {
    expect(html.match(/<section[^>]*aria-labelledby="([^"]+)"/g)).toHaveLength(2)
    const id = /<section[^>]*aria-labelledby="([^"]+)"/.exec(html)![1]
    expect(html).toContain(`<h3 id="${id}"`)
    expect(html).toContain('Identité')
  })

  it('les champs d’un groupe sont espacés par un jeton, et les groupes séparés par un filet', () => {
    expect(html).toMatch(/gap-x-5 gap-y-3/)
    expect(html).toMatch(/border-t border-line/)
    // Aucune valeur en dur : ni couleur ni taille en pixels
    expect(html).not.toMatch(/#[0-9a-f]{3,6}|\d+px/i)
  })
})
