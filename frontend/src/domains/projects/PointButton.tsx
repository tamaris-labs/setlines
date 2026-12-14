/**
 * « Demander un point » (E15, 0.3.0) : l'élu ou la DGS (public), le commanditaire ou le
 * dirigeant (entreprise) lisent le projet sans le modifier ; ils écrivent leur question, qui
 * entre au fil d'échanges du projet, et ses responsables sont prévenus aussitôt. Le bouton n'est
 * proposé qu'à qui peut commenter sans faire avancer le projet ; les autres ont « Discuter ».
 */
import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type ProjectDetail } from '../../api'
import { Button } from '../../components/ui/Button'
import { Field, Textarea } from '../../components/ui/Field'
import { FormShell } from '../../components/ui/FormShell'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

export function PointButton({ project: p }: { project: ProjectDetail }) {
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')
  const send = useMutation({
    mutationFn: () => api.project.point(p.id, text.trim()),
    onSuccess: (r) => {
      setText('')
      // Le retour nomme la personne prévenue quand elle est seule (0.7.2)
      toast.success(
        r.told === 1 && p.manager
          ? tr('Demande envoyée : {name} est prévenu(e)', { name: p.manager })
          : r.told
            ? tr('Demande envoyée : le responsable est prévenu')
            : tr('Demande ajoutée aux échanges du projet'),
      )
    },
  })
  if (!p.access.can_comment || p.access.can_update_progress) return null
  return (
    <>
      <Button size="sm" variant="secondary" onClick={() => setOpen(true)}>{tr('Demander un point')}</Button>
      <FormShell
        variant="center"
        open={open}
        onClose={() => setOpen(false)}
        title={tr('Demander un point')}
        description={tr('Votre message entre aux échanges du projet ; son responsable est prévenu aussitôt.')}
        validate={() => (text.trim() ? [] : [{ field: 'text', text: tr('Écrivez votre question') }])}
        onSubmit={() => send.mutateAsync()}
        submitLabel={tr('Envoyer la demande')}
      >
        <Field name="text" label={tr('Votre question')}>
          {(id, hint, invalid) => (
            <Textarea
              id={id}
              aria-describedby={hint}
              aria-invalid={invalid}
              rows={4}
              maxLength={2000}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder={tr('Par exemple : où en est le chantier avant le conseil du 12 ?')}
            />
          )}
        </Field>
      </FormShell>
    </>
  )
}
