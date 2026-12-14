import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type TrialData } from '../../api'
import { DATASETS } from '../../lib/datasets'
import { tr } from '../../lib/i18n'
import { Button, linkButton } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { Field, Input, Select } from '../../components/ui/Field'
import { FormShell } from '../../components/ui/FormShell'
import { toast } from '../../components/ui/toast'

const key = ['trial-data']

/** Données d'un essai (0.2.5) : l'administrateur charge un jeu d'exemple, repart de zéro ou
 * recharge un jeu, sans passer par la console de la plateforme. Absent d'une vraie organisation
 * et de la démonstration publique. */
export function TrialDataCard({ name }: { name: string }) {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: key, queryFn: api.trialData.state, retry: false })
  const [dataset, setDataset] = useState<string>('commune')
  const [resetOpen, setResetOpen] = useState(false)
  const [confirm, setConfirm] = useState('')
  const [next, setNext] = useState<string>('')
  const done = (s: TrialData, message: string) => {
    qc.setQueryData(key, s)
    // Tout le contenu a changé : chaque écran relit ses données
    void qc.invalidateQueries({ predicate: (query) => query.queryKey[0] !== key[0] })
    toast.success(message)
  }
  const load = useMutation({
    mutationFn: () => api.trialData.load(dataset),
    onSuccess: (s) => done(s, tr('Jeu d’exemple chargé')),
    onError: (e: Error) => toast.error(e.message),
  })
  const reset = useMutation({
    mutationFn: () => api.trialData.reset(confirm, next || null),
    onSuccess: (s) => {
      setResetOpen(false)
      setConfirm('')
      done(s, next ? tr('Organisation remise à zéro, jeu rechargé') : tr('Organisation remise à zéro'))
    },
  })
  const s = q.data
  if (!s?.applicable) return null
  const label = (id: string | null) => DATASETS.find((d) => d.id === id)?.label ?? id
  const options = DATASETS.filter((d) => s.datasets.some((x) => x.id === d.id))
  return (
    <Card>
      <CardHeader
        title={tr('Données de l’essai')}
        subtitle={tr('Pour essayer l’outil : chargez un jeu d’exemple fictif, ou repartez de zéro. Réservé aux organisations d’essai.')}
      />
      <div className="flex flex-col gap-4 px-5 pb-4">
        <span className="text-muted">
          {s.sample_dataset
            ? tr('Jeu chargé : {name}.', { name: tr(label(s.sample_dataset) ?? '') })
            : s.empty
              ? tr('L’organisation est vide.')
              : tr('L’organisation contient vos propres données.')}
        </span>
        {s.empty && (
          <div className="flex flex-wrap items-end gap-3">
            <Field label={tr('Jeu d’exemple')}>
              {(id) => (
                <Select id={id} value={dataset} onChange={(e) => setDataset(e.target.value)} className="w-80 max-w-full">
                  {options.map((d) => <option key={d.id} value={d.id}>{tr(d.detail)}</option>)}
                </Select>
              )}
            </Field>
            <Button size="sm" disabled={load.isPending} onClick={() => load.mutate()}>{load.isPending ? tr('Chargement…') : tr('Charger le jeu')}</Button>
          </div>
        )}
        {!s.empty && (
          <div>
            <Button size="sm" variant="danger" onClick={() => setResetOpen(true)}>{tr('Repartir de zéro…')}</Button>
          </div>
        )}
      </div>
      {resetOpen && (
        <FormShell
          variant="center"
          onClose={() => setResetOpen(false)}
          title={tr('Repartir de zéro')}
          description={tr('Tous les projets, demandes, risques, documents et personnes fictives disparaissent, y compris ce que vous avez ajouté. Restent les réglages, les vraies personnes et leurs rôles sur l’organisation.')}
          validate={() => (confirm.trim() === name ? [] : [{ field: 'confirm', text: tr('Le nom de l’organisation est à retaper pour confirmer') }])}
          // Confirmation : le nom tapé (l'envoi le refuse sinon)
          onSubmit={() => reset.mutateAsync()}
          submitLabel={tr('Remettre l’organisation à zéro')}
          destructive
          busyLabel={tr('Remise à zéro…')}
        >
          <div>
            <a className={linkButton('secondary')} href={api.privacy.exportUrl()} download>{tr('Télécharger l’export d’abord')}</a>
          </div>
          <Field name="next" label={tr('Ensuite')}>
            {(id, hint, invalid) => (
              <Select id={id} aria-describedby={hint} aria-invalid={invalid} value={next} onChange={(e) => setNext(e.target.value)} className="w-80 max-w-full">
                <option value="">{tr('Laisser l’organisation vide')}</option>
                {options.map((d) => <option key={d.id} value={d.id}>{tr('Charger : {name}', { name: tr(d.label) })}</option>)}
              </Select>
            )}
          </Field>
          <Field name="confirm" label={tr('Retapez le nom de l’organisation : {name}', { name })} required>
            {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} aria-required value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="off" />}
          </Field>
        </FormShell>
      )}
    </Card>
  )
}
