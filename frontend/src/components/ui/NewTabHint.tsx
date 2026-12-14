import { tr } from '../../lib/i18n'

/**
 * Mention lue par un lecteur d'écran après l'intitulé d'un lien qui s'ouvre dans un nouvel onglet
 * (RGAA 13.2, 0.9.1) : la personne est prévenue avant de changer de fenêtre. Ancrée en haut à
 * gauche : au bout d'un intitulé tronqué, sa place naturelle ferait déborder l'écran du téléphone.
 */
export function NewTabHint() {
  return <span className="sr-only left-0 top-0"> {tr('(nouvel onglet)')}</span>
}
