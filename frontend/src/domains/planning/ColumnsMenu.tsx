import { Button } from '../../components/ui/Button'
import { Menu, MenuCheck, MenuContent, MenuItem, MenuLabel, MenuSeparator, MenuTrigger } from '../../components/ui/Menu'
import { EXTRA_COLUMNS, maxExtra, REFERENCE_KEYS, toggleExtra, type ExtraKey } from '../../gantt/sheetColumns'
import { tr } from '../../lib/i18n'

/**
 * Colonnes du tableur choisies par la personne (0.4.0, plan § 3) : les six de base restent, les
 * autres s'ajoutent. Gardé dans son navigateur ; sans référence figée, ni écart ni dates réelles.
 */
export function ColumnsMenu({ extra, hasReference, onChange }: { extra: readonly ExtraKey[]; hasReference: boolean; onChange: (next: ExtraKey[]) => void }) {
  const offered = EXTRA_COLUMNS.filter((c) => hasReference || !REFERENCE_KEYS.includes(c.key))
  const shown = extra.filter((k) => offered.some((c) => c.key === k)).length
  const note = 'm-0 max-w-64 px-2.5 py-1.5 text-[length:var(--sl-text-min)] text-muted'
  return (
    <Menu>
      <MenuTrigger asChild>
        <Button size="sm" variant="ghost">
          {extra.length ? tr('Colonnes ({n})', { n: extra.length }) : tr('Colonnes')}
          <span aria-hidden="true" className="ml-1 text-muted">▾</span>
        </Button>
      </MenuTrigger>
      <MenuContent>
        <MenuLabel>{tr('Ajouter au tableur')}</MenuLabel>
        {offered.map((c) => (
          <MenuCheck key={c.key} checked={extra.includes(c.key)} onChange={() => onChange(toggleExtra(extra, c.key))}>
            {c.title}
          </MenuCheck>
        ))}
        {hasReference && <p className={note}>{tr('Colonnes de dates : les dates réelles remplacent celles de la référence, et inversement.')}</p>}
        <CapNote shown={shown} className={note} />
        {!hasReference && <p className={note}>{tr('Écart et dates réelles : une fois le projet lancé.')}</p>}
        <MenuSeparator />
        <MenuItem disabled={!extra.length} onSelect={() => onChange([])}>
          {tr('Rétablir les colonnes de base')}
        </MenuItem>
      </MenuContent>
    </Menu>
  )
}

/** Largeur du Gantt mesurée à l'ouverture du menu, celle qui fixe le plafond (vérification 0.4.0 : la fenêtre moins le menu se trompait d'une colonne à 1440 px). */
function ganttWidth(doc: Pick<Document, 'querySelector'> | undefined = typeof document === 'undefined' ? undefined : document): number {
  return doc?.querySelector<HTMLElement>('[data-gantt-scroller]')?.clientWidth || 1200
}

/** Plafond selon la largeur : dire ce qui attend, au lieu de cocher sans effet visible (relecture ergonome 0.4.0). */
function CapNote({ shown, className }: { shown: number; className: string }) {
  const cap = maxExtra(ganttWidth())
  return shown > cap ? <p role="status" className={className}>{tr('Écran trop étroit : {k} colonnes ajoutées sur {n} s’affichent.', { k: cap, n: shown })}</p> : null
}
