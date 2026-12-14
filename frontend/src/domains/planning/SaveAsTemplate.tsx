import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api } from '../../api'
import { Button } from '../../components/ui/Button'
import { Field, Input } from '../../components/ui/Field'
import { FormShell } from '../../components/ui/FormShell'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

/**
 * Enregistrer le planning du projet comme modèle de l'organisation (0.3.1, A3) : il se propose
 * ensuite à la création d'un projet et dans l'onglet Planning d'un projet vide. Le modèle garde les
 * noms, les durées, les jalons et les liens, sans personne ni montant.
 */
export function SaveAsTemplate({ projectId }: { projectId: string }) {
  const qc = useQueryClient()
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')

  const submit = async () => {
    const saved = await api.planTemplates.save(projectId, { name: name.trim() })
    qc.invalidateQueries({ queryKey: ['templates'] })
    qc.invalidateQueries({ queryKey: ['plan-templates'] })
    toast.success(tr('Modèle « {name} » enregistré', { name: saved.name }))
  }

  return (
    <>
      <Button
        size="sm"
        variant="ghost"
        onClick={() => {
          // Nom vide : celui d’un projet restreint ne se publie pas par défaut (vérification 0.3.1)
          setName('')
          setOpen(true)
        }}
      >
        {tr('Enregistrer comme modèle')}
      </Button>
      <FormShell
        variant="center"
        open={open}
        onClose={() => setOpen(false)}
        title={tr('Enregistrer comme modèle')}
        description={tr('Les noms des phases, tâches et jalons, leurs durées en jours ouvrés et leurs liens seront proposés à toute l’organisation pour créer un projet. Ni personne, ni montant, ni avancement n’est gardé.')}
        validate={() => (name.trim().length >= 2 ? [] : [{ field: 'name', text: tr('Le nom du modèle est à renseigner (deux caractères au moins)') }])}
        onSubmit={submit}
        submitLabel={tr('Enregistrer le modèle')}
      >
        <Field name="name" label={tr('Nom du modèle')}>
          {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} value={name} maxLength={120} placeholder={tr('Par exemple : Travaux de bâtiment')} onChange={(e) => setName(e.target.value)} />}
        </Field>
      </FormShell>
    </>
  )
}
