import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type FeedbackKind } from '../api'
import type { Issue } from '../lib/apiError'
import { usePreferences } from '../lib/preferences'
import { Field, Input, Textarea } from './ui/Field'
import { FormShell } from './ui/FormShell'
import { Segmented } from './ui/Tabs'
import { toast } from './ui/toast'
import { tr } from '../lib/i18n'

const kinds = [
  ['bug', tr('Anomalie')],
  ['idea', tr('Idée')],
  ['question', tr('Question')],
] as const

/** Formulaire de retour : il joint le contexte d'affichage pour faciliter le traitement. */
export function FeedbackDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const prefs = usePreferences()
  const [kind, setKind] = useState<FeedbackKind>('idea')
  const [title, setTitle] = useState('')
  const [message, setMessage] = useState('')

  const send = useMutation({
    mutationFn: () =>
      api.feedback.create({
        kind,
        title,
        message,
        page: window.location.hash || '#/',
        context: {
          style: prefs.style,
          theme: prefs.theme,
          density: prefs.density,
          viewport: `${window.innerWidth}×${window.innerHeight}`,
          user_agent: navigator.userAgent,
          app_version: '0.1.0',
        },
      }),
    onSuccess: () => {
      toast.success(tr('Merci, votre retour est enregistré'))
      setTitle('')
      setMessage('')
    },
  })

  const check = (): Issue[] => [
    ...(title.trim().length < 3 ? [{ field: 'title', text: tr('Le titre est à renseigner (trois caractères au moins)') }] : []),
    ...(message.trim().length < 3 ? [{ field: 'message', text: tr('La description est à renseigner (trois caractères au moins)') }] : []),
  ]

  return (
    <FormShell
      variant="center"
      open={open}
      onClose={() => onOpenChange(false)}
      title={tr('Envoyer un retour')}
      description={tr('Une anomalie, une idée, une question : tout retour aide à améliorer Setlines.')}
      validate={check}
      onSubmit={() => send.mutateAsync()}
      submitLabel={tr('Envoyer le retour')}
      busyLabel={tr('Envoi…')}
    >
      <Segmented label={tr('Type de retour')} value={kind} options={kinds} onChange={setKind} />
      <Field name="title" label={tr('Titre')} hint={tr('En une phrase')}>
        {(id, hint, invalid) => (
          <Input
            id={id}
            aria-describedby={hint}
            aria-invalid={invalid}
            value={title}
            maxLength={140}
            onChange={(e) => setTitle(e.target.value)}
            placeholder={tr('Ex. : pouvoir filtrer la carte par équipe')}
          />
        )}
      </Field>
      <Field name="message" label={tr('Description')} hint={tr('Ce que vous faisiez, ce que vous attendiez, ce qui s\'est passé')}>
        {(id, hint, invalid) => <Textarea id={id} aria-describedby={hint} aria-invalid={invalid} value={message} maxLength={5000} rows={5} onChange={(e) => setMessage(e.target.value)} />}
      </Field>
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Votre nom, la page, le style d\'affichage et le navigateur sont joints automatiquement.')}</p>
    </FormShell>
  )
}
