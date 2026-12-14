import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'
import { useFavorite } from '../../lib/useFavorite'

/** Étoile : épingle l'écran courant en haut de la barre latérale (pour la personne seule). */
export function FavoriteStar({ projectId, view, label }: { projectId: string | null; view: string; label: string }) {
  const fav = useFavorite(projectId, view, label)
  return (
    <button
      type="button"
      aria-pressed={fav.on}
      aria-label={fav.on ? tr('Retirer des favoris : {label}', { label }) : tr('Ajouter aux favoris : {label}', { label })}
      title={fav.on ? tr('Retirer des favoris') : tr('Ajouter aux favoris')}
      disabled={fav.pending || !fav.ready}
      onClick={fav.toggle}
      className={cn('inline-flex min-h-[var(--sl-target-min)] min-w-[var(--sl-target-min)] shrink-0 items-center justify-center rounded-ui-sm px-1.5 text-[1.1em] leading-none hover:bg-sunken', fav.on ? 'text-swell' : 'text-muted hover:text-ink')}
    >
      {fav.on ? '★' : '☆'}
    </button>
  )
}
