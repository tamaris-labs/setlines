import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api } from '../../api'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { Field, Select } from '../../components/ui/Field'
import { tr } from '../../lib/i18n'
import { PRESET_LABEL } from '../../lib/modules'
import { useMe } from '../../lib/session'

type Size = 'equipe' | 'structure' | 'portefeuille'

/**
 * Premier démarrage d'une installation (0.6.0, P1 « montrer moins ») : l'administration choisit
 * la taille (« Équipe » proposée) et le secteur (« public » par défaut) avant tout le reste.
 * Une organisation déjà réglée, ou plus ancienne, ne voit pas cette étape.
 */
export function SizeStep() {
  const me = useMe().data
  const qc = useQueryClient()
  const admin = Boolean(me?.is_admin && !me?.demo_organisation)
  const q = useQuery({ queryKey: ['modules'], queryFn: api.modules.get, enabled: admin, retry: false })
  const [size, setSize] = useState<Size>('equipe')
  const [sector, setSector] = useState<'public' | 'private'>('public')
  const save = useMutation({
    mutationFn: async () => {
      await api.procurement.setSector(sector)
      return api.modules.set({ preset: size })
    },
    onSuccess: () => qc.invalidateQueries(),
  })
  if (!admin || !q.data?.size_to_choose) return null
  return (
    <Card>
      <CardHeader
        title={tr('Taille et secteur de l’organisation')}
        subtitle={tr('Les fonctions montrées suivent la taille. Tout se change ensuite dans Réglages › Fonctions, sans rien perdre.')}
      />
      <div className="flex flex-wrap items-end gap-4 px-5 pb-4">
        <Field label={tr('Taille')}>
          {(id) => (
            <Select id={id} value={size} onChange={(e) => setSize(e.target.value as Size)}>
              {(Object.keys(PRESET_LABEL) as Size[]).map((s) => (
                <option key={s} value={s}>
                  {PRESET_LABEL[s]}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field label={tr('Secteur')}>
          {(id) => (
            <Select id={id} value={sector} onChange={(e) => setSector(e.target.value as 'public' | 'private')}>
              <option value="public">{tr('Public')}</option>
              <option value="private">{tr('Privé')}</option>
            </Select>
          )}
        </Field>
        <Button size="sm" disabled={save.isPending} onClick={() => save.mutate()}>
          {tr('Enregistrer')}
        </Button>
      </div>
      {save.isError && (
        <p role="alert" className="m-0 px-5 pb-4 text-danger">
          {tr('Enregistrement impossible : réessayez.')}
        </p>
      )}
    </Card>
  )
}
