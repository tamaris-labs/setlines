import type { Budget, BudgetLineItem } from '../../api'
import { eurosExact } from '../../lib/format'
import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'

/**
 * Contrôle des crédits (0.5.0, lot 3), d'après la maquette validée le 27/11 : le disponible de
 * chaque ligne (prévu − engagé) remplace le « % engagé », et la nouvelle commande dit, dès la
 * saisie, si elle dépasse ce disponible. Le serveur fait foi : il refuse en mode « bloquer ».
 */
export function Available({ l }: { l: BudgetLineItem }) {
  if (l.available === undefined) return null
  const over = l.available < 0
  const used = l.amount > 0 ? Math.min(100, Math.round((l.committed / l.amount) * 100)) : over ? 100 : 0
  return (
    <span className={cn('flex w-full shrink-0 flex-col items-end text-right font-data font-semibold whitespace-nowrap lg:w-48', over && 'text-rough')}>
      {over ? tr('dépassé de {amount}', { amount: eurosExact(-l.available) }) : tr('disponible {amount}', { amount: eurosExact(l.available) })}
      <span aria-hidden="true" className="mt-0.5 h-1 w-full overflow-hidden rounded-full bg-sunken">
        <span className={cn('block h-full', over ? 'bg-rough' : 'bg-ink/35')} style={{ width: `${used}%` }} />
      </span>
    </span>
  )
}

/** Dépassement d'une commande à venir : montant au-delà du disponible de sa ligne, ou 0. */
export function overrunOf(b: Budget, lineId: string, amount: number): number {
  const line = b.lines.find((l) => l.id === lineId)
  if (!line || line.available === undefined || !(amount > 0)) return 0
  // Comme le serveur : le dépassement de la ligne une fois la commande passée (déjà dépassée,
  // il s'ajoute à l'existant)
  return Math.round(Math.max(0, amount - line.available) * 100) / 100
}

/** Libellé de la ligne dans la liste de la commande : son disponible d'abord, lisible au
 * téléphone où la liste coupe la fin du libellé (relecture ergonome, 0.5.0) */
export function lineOption(b: Budget, l: BudgetLineItem): string {
  const base = `${b.labels[l.section]} ${l.fiscal_year} · ${l.label}`
  if (l.available === undefined || b.credit_control === 'off') return base
  const state = l.available < 0 ? tr('dépassée de {amount}', { amount: eurosExact(-l.available) }) : tr('disponible {amount}', { amount: eurosExact(l.available) })
  return `${state} · ${base}`
}

/** Message sous la commande : rien, l'avertissement (« avertir ») ou le refus (« bloquer »). La
 * zone annoncée reste dans la page ; seul son texte change, pour que les lecteurs d'écran le lisent. */
export function OrderCredit({ b, lineId, amount, id }: { b: Budget; lineId: string; amount: number; id: string }) {
  const mode = b.credit_control ?? 'off'
  if (mode === 'off' || b.lines.length === 0) return null
  if (!lineId) return <p className="m-0 w-full text-[length:var(--sl-text-small)] text-muted">{tr('Sans ligne de budget, la commande n’est pas contrôlée.')}</p>
  const over = overrunOf(b, lineId, amount)
  const blocked = mode === 'block'
  return (
    <div role={blocked ? 'alert' : 'status'} className="w-full empty:hidden">
      {over > 0 && (
        <p id={id} tabIndex={-1} className={cn('m-0 rounded-ui-sm border-l-4 py-2 pr-3 pl-4', blocked ? 'border-rough bg-[var(--sl-rough-soft)]' : 'border-swell bg-[var(--sl-swell-soft)]')}>
          <strong className="block">{tr('La commande dépasse de {amount} le disponible de la ligne.', { amount: eurosExact(over) })}</strong>
          {blocked ? tr('Votre organisation bloque les dépassements : augmentez la ligne ou réduisez la commande.') : tr('Elle sera enregistrée. Augmentez la ligne si la dépense est décidée.')}
        </p>
      )}
    </div>
  )
}
