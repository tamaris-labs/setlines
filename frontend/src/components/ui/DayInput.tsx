/**
 * Champ de date des absences (N23) : le sélecteur natif suit la langue du navigateur
 * (« mm/dd/yyyy » sur un poste en anglais) ; la date choisie est redite en clair, dans la langue
 * de l'application, sous le champ, pour qu'un 03/12 ne se lise pas 12 mars au lieu de 3 décembre.
 */
import type { InputHTMLAttributes } from 'react'

import { dateLang, day } from '../../lib/format'

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, 'type' | 'value'> & { value: string }

export function DayInput({ value, ...rest }: Props) {
  return (
    <>
      <input type="date" lang={dateLang()} value={value} {...rest} />
      <span className="min-h-[1.2em] text-[length:var(--sl-text-min)] text-muted" aria-live="polite">
        {value ? day(value) : ''}
      </span>
    </>
  )
}
