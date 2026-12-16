import type { ExceptionalKind } from '../api'
import { kindLabel } from '../lib/timesheet'
import { tr } from '../lib/i18n'
import { Field, Select } from './ui/Field'

/**
 * Type d'une intervention un jour non travaillé (1.1.8) : astreinte, heures supplémentaires ou
 * intervention d'un prestataire. Un prestataire n'a que l'intervention : le choix se lit sans
 * liste.
 */
export function TimeKindPicker({ kinds, value, onChange, hint }: { kinds: readonly ExceptionalKind[]; value: ExceptionalKind; onChange: (kind: ExceptionalKind) => void; hint?: string }) {
  if (kinds.length <= 1)
    return (
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
        {tr('Jour non travaillé : saisi comme {kind}', { kind: kindLabel(kinds[0] ?? 'intervention').toLowerCase() })}
      </p>
    )
  return (
    <Field label={tr('Type pour un jour non travaillé')} hint={hint}>
      {(id, describedBy) => (
        <Select id={id} aria-describedby={describedBy} value={value} onChange={(e) => onChange(e.target.value as ExceptionalKind)} className="w-auto">
          {kinds.map((k) => (
            <option key={k} value={k}>
              {kindLabel(k)}
            </option>
          ))}
        </Select>
      )}
    </Field>
  )
}
