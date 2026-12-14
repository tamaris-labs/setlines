import { useState } from 'react'

import { Button } from '../../../components/ui/Button'
import { Field, Input, Select } from '../../../components/ui/Field'
import { FormGrid, FormShell, type FormShellVariant } from '../../../components/ui/FormShell'
import { tr } from '../../../lib/i18n'

/**
 * Coque des fenêtres (cahier 0.7, § 2) : panneau latéral et fenêtre centrée. L'envoi est refusé
 * une fois pour montrer l'erreur sous le champ, puis réussit.
 */
export function FormShellDemo() {
  const [open, setOpen] = useState<FormShellVariant | null>(null)
  const [label, setLabel] = useState('')
  const [tries, setTries] = useState(0)
  const close = () => {
    setOpen(null)
    setLabel('')
    setTries(0)
  }
  return (
    <div className="flex flex-wrap gap-2">
      <Button onClick={() => setOpen('side')}>{tr('Ouvrir le panneau latéral')}</Button>
      <Button onClick={() => setOpen('center')}>{tr('Ouvrir la fenêtre centrée')}</Button>
      {open && open !== 'page' && (
        <FormShell
          variant={open}
          onClose={close}
          title={tr('Nouveau risque')}
          description={tr('Probabilité × impact, de 1 à 4.')}
          validate={() => (label.trim() ? [] : [{ field: 'label', text: tr('Le libellé est à renseigner') }])}
          onSubmit={() => {
            setTries((n) => n + 1)
            return tries ? new Promise((r) => setTimeout(r, 800)) : Promise.reject(Object.assign(new Error(tr('Enregistrement refusé')), { issues: [{ field: 'owner_id', text: tr('choix invalide') }] }))
          }}
          submitLabel={tr('Créer le risque')}
          danger={{ label: tr('Supprimer le risque'), onClick: close }}
        >
          <Field name="label" label={tr('Risque ou point d’attention')} required>
            {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} value={label} onChange={(e) => setLabel(e.target.value)} />}
          </Field>
          <FormGrid>
            <Field name="owner_id" label={tr('Porteur')}>
              {(id, hint, invalid) => (
                <Select id={id} aria-describedby={hint} aria-invalid={invalid}>
                  <option>{tr('Sans porteur')}</option>
                </Select>
              )}
            </Field>
            <Field name="due_date" label={tr('Échéance')}>
              {(id, hint, invalid) => <Input id={id} type="date" aria-describedby={hint} aria-invalid={invalid} />}
            </Field>
          </FormGrid>
        </FormShell>
      )}
    </div>
  )
}
