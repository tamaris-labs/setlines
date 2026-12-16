/**
 * Dessins du jalon et de la phase, posés dans un bouton de 24 px de haut au moins (WCAG 2.5.8,
 * 1.0.3) : un jalon ou une phase proche d'une autre cible, selon les dates des données, faisait
 * échouer le contrôle d'accessibilité. Le bouton porte la cible ; le dessin garde sa taille.
 */

/** Losange de 14 px du jalon, dans sa couleur, cerclé s'il est sur le chemin critique. */
export function MilestoneMark({ tone, critical }: { tone: string; critical: boolean }) {
  return (
    <span
      aria-hidden="true"
      className="block size-3.5 rotate-45 rounded-ui-xs"
      style={{ background: tone, outline: critical ? '2px solid var(--sl-rough)' : undefined, outlineOffset: 2 }}
    />
  )
}

/** Rayures d'une intervention exceptionnelle (1.1.8), barre et légende : jetons neutres, pas de teinte de la mer */
export const EXCEPTIONAL_STRIPES = 'repeating-linear-gradient(90deg, var(--sl-accent-soft) 0 4px, var(--sl-line) 4px 8px)'
/** Hachures d'une tâche confiée à un prestataire */
export const VENDOR_STRIPES = 'repeating-linear-gradient(135deg, var(--sl-accent-soft) 0 6px, var(--sl-sunken) 6px 12px)'

/** Barre de 10 px de la phase, sur toute la largeur de son bouton. */

export function PhaseMark() {
  return <span aria-hidden="true" className="block h-2.5 w-full rounded-full bg-muted/70" />
}
