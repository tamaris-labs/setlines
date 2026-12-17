/** Fenêtre centrée : jamais plus haute que l'écran, son contenu défile (retour du 14 novembre,
 * « Créer le projet » au téléphone) ; le défilement ne se transmet pas à la page derrière. */
export const CENTERED_DIALOG =
  'fixed top-[12vh] left-1/2 z-70 w-[min(var(--sl-dialog-w-center),calc(100vw-32px))] -translate-x-1/2 ' +
  'max-h-[calc(100dvh-12vh-16px)] overflow-y-auto overscroll-contain ' +
  'rounded-ui border border-line bg-surface p-5 pt-0 text-ink shadow-pop'

/** Panneau latéral (règle des panneaux, 0.6.5) : créer et modifier à côté de l'écran d'origine,
 * qui reste visible ; tout l'écran au téléphone ; son pied (`DialogFooter`) reste collé en bas. */
export const SIDE_DIALOG =
  'fixed inset-y-0 right-0 z-70 h-full w-full overflow-y-auto overscroll-contain ' +
  'border-l border-line bg-surface p-5 pt-0 text-ink shadow-pop sm:w-[var(--sl-dialog-w-side)] ' +
  // Au-dessus du clavier du téléphone et de la tablette, comme FormShell (lib/keyboard, 0.7.3)
  'max-lg:top-[var(--sl-visual-top,0px)] max-lg:bottom-[var(--sl-keyboard-inset,0px)] max-lg:h-auto'

/**
 * En-tête collé en haut (cahier 0.7, § 2.4) : la marge du haut est la sienne, pas celle de la
 * fenêtre (`pt-0` ci-dessus). Un élément collé s'arrête sous la marge de la zone qui défile : avec
 * la marge sur la fenêtre, le texte défilait dans cette bande, au-dessus du titre (fiches T-18 et
 * T-273, essai du propriétaire au téléphone, 17/12 ; 20 px aussi à l'ordinateur).
 */
export const DIALOG_HEAD = 'sl-dialog-head sticky top-0 z-20 flex items-start gap-2 bg-surface px-5 pt-5 pb-2'
/** Plein écran au téléphone : la marge de l'encoche dans l'en-tête (0.7.4) */
export const DIALOG_HEAD_SIDE = 'max-sm:pt-[calc(1.25rem+var(--sl-safe-top))]'

/** Pied de panneau collé en bas : le bouton plein reste à portée quand le contenu défile. */
export const DIALOG_FOOTER =
  'sl-dialog-footer sticky bottom-0 z-10 -mx-5 -mb-5 mt-5 flex flex-wrap justify-end gap-2 ' +
  'border-t border-line bg-surface px-5 py-3 max-sm:pb-[calc(0.75rem+var(--sl-safe-bottom))]'

/** Fermer : 44 px, la cible du doigt, sur tout écran (§ 12.35) ; dans l'en-tête, alignée sur la
 * première ligne du titre, son glyphe sur le bord droit des champs (panel 0.7.1). */
export const DIALOG_CLOSE =
  '-mt-2.5 -mr-3.5 flex h-11 w-11 shrink-0 items-center justify-center rounded-ui-sm ' +
  'text-muted hover:bg-sunken hover:text-ink ' +
  // Anneau tracé à l'intérieur (0.7.4) : jamais rogné par le bord d'un panneau plein écran
  'focus-visible:outline-offset-[-2px]'
