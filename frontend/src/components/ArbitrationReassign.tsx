import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type ArbitrationItem } from '../api'
import { tr } from '../lib/i18n'
import { Combobox } from './ui/Combobox'
import { Field } from './ui/Field'
import { FormShell } from './ui/FormShell'
import type { Issue } from '../lib/apiError'
import { toast } from './ui/toast'
import { coded } from '../lib/codes'

/**
 * Changer de destinataire d'un arbitrage en attente (0.6.1, étude personnes défaillantes § 5 C1) :
 * le fil, l'échéance et l'historique restent ; le journal du projet dit l'ancien et le nouveau.
 * Le serveur revérifie que le nouveau destinataire lit le projet.
 */
export function ReassignDialog({ r, onClose }: { r: ArbitrationItem; onClose: () => void }) {
  const qc = useQueryClient()
  const [to, setTo] = useState('')
  const people = useQuery({ queryKey: ['arbitration-recipients', r.project_id], queryFn: () => api.arbitrations.recipients(r.project_id) })
  const send = async () => {
    const done = await api.arbitrations.reassign(r.id, to)
    toast.success(tr('Arbitrage confié à {name}', { name: done.recipient }))
    qc.invalidateQueries({ queryKey: ['arbitrations'] })
    qc.invalidateQueries({ queryKey: ['me', 'arbitrations'] })
    qc.invalidateQueries({ queryKey: ['project', r.project_id], exact: true })
  }
  const check = (): Issue[] => (to ? [] : [{ field: 'recipient_id', text: tr('Choisissez le nouveau destinataire') }])
  const options = (people.data ?? []).filter((p) => p.id !== r.recipient_id).map((p) => ({ id: p.id, label: p.name, hint: p.title ?? undefined }))
  return (
    <FormShell
      variant="center"
      onClose={onClose}
      title={tr('Changer de destinataire')}
      description={tr('{project} : l’arbitrage attendu de {recipient} garde son fil et son échéance.', { project: coded({ code: r.project_code, name: r.project }), recipient: r.recipient })}
      validate={check}
      onSubmit={send}
      submitLabel={tr('Changer de destinataire')}
    >
      <Field name="recipient_id" label={tr('Nouveau destinataire')} hint={tr('Une personne qui lit le projet. Le journal du projet garde l’ancien et le nouveau.')} required>
        {(id, hint, invalid) => <Combobox id={id} aria-describedby={hint} aria-invalid={invalid} aria-label={tr('Nouveau destinataire')} placeholder={tr('Choisir…')} value={to} onChange={setTo} options={options} recentKey="person" />}
      </Field>
    </FormShell>
  )
}
