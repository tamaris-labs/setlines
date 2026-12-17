import { describe, expect, it } from 'vitest'

import { CENTERED_DIALOG, DIALOG_CLOSE, DIALOG_FOOTER, DIALOG_HEAD, SIDE_DIALOG } from './dialogClasses'

describe('fenêtre centrée', () => {
  // Retour du 14 novembre : « Créer le projet » dépassait l'écran du téléphone sans défiler
  it('défile quand son contenu dépasse la hauteur de l’écran', () => {
    expect(CENTERED_DIALOG).toContain('overflow-y-auto')
    expect(CENTERED_DIALOG).toMatch(/max-h-\[[^\]]*dvh/)
  })
})

describe('règle des panneaux (0.6.5)', () => {
  it('le panneau latéral prend tout l’écran au téléphone et défile seul', () => {
    expect(SIDE_DIALOG).toMatch(/(^| )w-full( |$)/)
    expect(SIDE_DIALOG).toContain('sm:w-[var(--sl-dialog-w-side)]')
    expect(SIDE_DIALOG).toContain('overflow-y-auto')
    expect(SIDE_DIALOG).toContain('overscroll-contain')
  })

  it('le pied reste collé en bas', () => {
    expect(DIALOG_FOOTER).toContain('sticky')
    expect(DIALOG_FOOTER).toContain('bottom-0')
  })

  it('Fermer fait 44 px', () => {
    expect(DIALOG_CLOSE).toContain('h-11')
    expect(DIALOG_CLOSE).toContain('w-11')
  })
})

describe('en-tête collé des fenêtres (1.2.1)', () => {
  // Fiches T-18 et T-273 au téléphone (17/12) : le texte défilait au-dessus du titre, dans la
  // marge du haut de la fenêtre, où l'en-tête collé ne monte pas
  it('la fenêtre n’a pas de marge en haut, l’en-tête porte la sienne', () => {
    expect(CENTERED_DIALOG).toMatch(/(^| )pt-0( |$)/)
    expect(SIDE_DIALOG).toMatch(/(^| )pt-0( |$)/)
    expect(SIDE_DIALOG).not.toMatch(/(^| )max-sm:pt-/)
    expect(DIALOG_HEAD).toMatch(/sticky top-0/)
    expect(DIALOG_HEAD).toMatch(/(^| )pt-5( |$)/)
  })
})
