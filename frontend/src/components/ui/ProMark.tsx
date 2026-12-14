import { tr } from '../../lib/i18n'
import { cn } from '../../lib/cn'

/**
 * Marque « Pro » (0.3.1) : la fonction relève de la version payante. Sobre, aux jetons du style.
 * Depuis la 0.6.0, une licence l'ouvre (Réglages › Fonctions, carte « Version Pro ») ; la marque
 * informe, le serveur décide.
 */
export function ProMark({ className }: { className?: string }) {
  return (
    <span
      title={tr('Version Pro : ouverte par une licence, dans Réglages › Fonctions.')}
      className={cn('inline-flex items-center rounded-ui-sm border border-accent px-1.5 text-[length:var(--sl-text-min)] font-semibold uppercase tracking-wide text-accent', className)}
    >
      {tr('Pro')}
    </span>
  )
}

/**
 * Fonction Pro que la licence n'ouvre pas (1.1.1, propriétaire, 13/12) : un mot à sa place, au lieu
 * d'une disparition silencieuse. `what` nomme la fonction.
 */
export function ProNote({ what, className }: { what: string; className?: string }) {
  return (
    <p className={cn('m-0 flex flex-wrap items-center gap-2 text-[length:var(--sl-text-small)] text-muted', className)}>
      <ProMark />
      {tr('{what} : version Pro, ouverte par une licence dans Réglages › Fonctions.', { what })}
    </p>
  )
}

/**
 * Socle et Pro distingués dans la démonstration (1.1.1, propriétaire, 13/12) : la démonstration
 * ouvre tout ; une phrase dit ce que marque « Pro ».
 */
export function ProExplained({ className }: { className?: string }) {
  return (
    <p className={cn('m-0 flex flex-wrap items-center gap-2 rounded-ui-sm bg-sunken px-3 py-2 text-[length:var(--sl-text-small)] text-muted', className)}>
      <ProMark />
      {tr('La démonstration ouvre tout. Ce qui est marqué Pro relève de la version Pro, ouverte par une licence ; le reste forme le socle, libre et téléchargeable.')}
    </p>
  )
}
