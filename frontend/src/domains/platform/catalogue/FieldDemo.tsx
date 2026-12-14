import { useState } from 'react'

import { Checkbox, Field, Input, RadioGroup, Select, Textarea } from '../../../components/ui/Field'
import { ErrorNotice } from '../../../components/ui/ErrorNotice'
import { tr } from '../../../lib/i18n'

/** Champs et erreurs (cahier 0.7, § 4) : aide, erreur sous le champ, case, choix, zone de texte, avis d'erreur. */
export function FieldDemo() {
  const [again, setAgain] = useState(true)
  const [model, setModel] = useState<'waterfall' | 'kanban' | 'scrum'>('waterfall')
  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-4 lg:grid-cols-3">
        <Field label={tr('Nom du projet')} hint={tr('Visible dans tout le portefeuille')} required>
          {(id, hint) => <Input id={id} aria-describedby={hint} defaultValue={tr('Rénovation de la médiathèque')} />}
        </Field>
        <Field label={tr('Échéance')} error={tr('L’échéance ne peut pas précéder le début')}>
          {(id, hint, invalid) => <Input id={id} type="date" aria-describedby={hint} aria-invalid={invalid} defaultValue="2026-01-15" />}
        </Field>
        <Field label={tr('Urgence')}>
          {(id) => (
            <Select id={id} defaultValue="normal">
              <option value="normal">{tr('Normale')}</option>
              <option value="high">{tr('Haute')}</option>
            </Select>
          )}
        </Field>
      </div>
      <Field label={tr('Le besoin')} hint={tr('Au moins 10 caractères')}>
        {(id, hint) => <Textarea id={id} aria-describedby={hint} />}
      </Field>
      <div className="grid gap-4 lg:grid-cols-2">
        <RadioGroup label={tr('Modèle')} value={model} onChange={setModel} options={[
          { value: 'waterfall', label: tr('Par phases') },
          { value: 'kanban', label: tr('Kanban'), hint: tr('Flux continu') },
          { value: 'scrum', label: tr('Scrum') },
        ]} />
        <Checkbox label={tr('Créer encore')} checked={again} onChange={setAgain} hint={tr('La fenêtre reste ouverte pour le suivant')} />
      </div>
      <ErrorNotice error={[{ text: tr('Le portefeuille n’accepte plus de projet cette année.') }]} />
    </div>
  )
}
