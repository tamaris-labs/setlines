import { describe, expect, it } from 'vitest'

import { CENTERED_DIALOG, DIALOG_CLOSE, DIALOG_FOOTER, SIDE_DIALOG } from './dialogClasses'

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
