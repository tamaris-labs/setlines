import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type AiExpertAdmin, type AiExpertInput } from '../../api'
import { fileStem } from '../../lib/assistant'
import { download } from '../../lib/download'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { askConfirm } from '../../components/ui/confirm'
import { Field, Input, Textarea } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { tr, locale } from '../../lib/i18n'

/**
 * Experts de l'assistant (rc.14) : compléter ceux de l'éditeur, créer ceux de l'organisation,
 * les exporter et les importer. Les consignes et le référentiel de l'éditeur ne sont pas affichés.
 */
export function ExpertsPanel() {
  const qc = useQueryClient()
  const experts = useQuery({ queryKey: ['ai-experts-admin'], queryFn: api.ai.expertsAdmin })
  const [editing, setEditing] = useState<string | null>(null)
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ['ai-experts-admin'] })
    qc.invalidateQueries({ queryKey: ['ai-experts'] })
  }
  const create = useMutation({
    mutationFn: () => api.ai.createExpert({ name: tr('Nouvel expert'), tools: [], active: false }),
    onSuccess: (e) => {
      refresh()
      setEditing(e.id)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const importing = useMutation({
    mutationFn: (file: File) => api.ai.importExpert(file),
    onSuccess: (e) => {
      refresh()
      toast.success(tr('Expert importé : {name}', { name: e.name }))
    },
    onError: (e: Error) => toast.error(e.message),
  })

  return (
    <Card>
      <CardHeader
        title={tr('Experts')}
        subtitle={tr('Des consignes, des documents de référence et des outils. Un expert lit avec l’identité de la personne, jamais au-delà.')}
        actions={
          <div className="flex flex-wrap gap-2">
            <label className="cursor-pointer rounded-ui-sm border border-line px-3 py-1.5 text-[length:var(--sl-text-small)] hover:border-accent">{tr('Importer')}<input
                type="file"
                accept=".json,application/json"
                className="sr-only"
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f) importing.mutate(f)
                  e.target.value = ''
                }}
              />
            </label>
            <Button size="sm" variant="secondary" disabled={create.isPending} onClick={() => create.mutate()}>{tr('Créer un expert')}</Button>
          </div>
        }
      />
      <ul className="m-0 flex list-none flex-col divide-y divide-line p-0">
        {(experts.data ?? []).map((e) => (
          <li key={e.id} className="px-5 py-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold">{e.name}</span>
              <Badge tone={e.origin === 'editeur' ? 'neutral' : 'accent'}>{e.origin === 'editeur' ? tr('Fourni') : tr('Organisation')}</Badge>
              {!e.active && <Badge>{tr('Masqué')}</Badge>}
              {e.documents.length > 0 && <span className="text-muted">{tr('{length} document(s)', { length: e.documents.length })}</span>}
              <span className="ml-auto">
                <Button size="sm" variant="ghost" onClick={() => setEditing(editing === e.id ? null : e.id)}>
                  {editing === e.id ? tr('Fermer') : e.origin === 'editeur' ? tr('Compléter') : tr('Modifier')}
                </Button>
              </span>
            </div>
            {e.description && <p className="m-0 mt-1 text-muted">{e.description}</p>}
            {editing === e.id && <ExpertEditor expert={e} onSaved={refresh} onDeleted={() => (setEditing(null), refresh())} />}
          </li>
        ))}
      </ul>
    </Card>
  )
}

function ExpertEditor({ expert, onSaved, onDeleted }: { expert: AiExpertAdmin; onSaved: () => void; onDeleted: () => void }) {
  const publisher = expert.origin === 'editeur'
  const tools = useQuery({ queryKey: ['ai-expert-tools'], queryFn: api.ai.expertTools, enabled: !publisher })
  const [form, setForm] = useState<AiExpertInput>({
    name: expert.name,
    description: expert.description,
    instructions: expert.instructions,
    tools: expert.tools,
    token_cap: expert.token_cap,
    model: expert.model,
    active: expert.active,
  })
  const models = useQuery({ queryKey: ['ai-expert-models'], queryFn: api.ai.expertModels })
  /** Modèle conseillé par l’éditeur (rc.18) : chez le fournisseur qui le connaît seulement */
  const advised = publisher ? models.data?.advised?.[expert.id] : undefined
  const body = (): AiExpertInput =>
    publisher ? { instructions: form.instructions, token_cap: form.token_cap, model: form.model || null, active: form.active } : { ...form, model: form.model || null }
  const save = useMutation({
    mutationFn: () => api.ai.saveExpert(expert.id, body()),
    onSuccess: () => {
      onSaved()
      toast.success(tr('Expert enregistré'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const addDoc = useMutation({
    mutationFn: (file: File) => api.ai.addExpertDocument(expert.id, file),
    onSuccess: onSaved,
    onError: (e: Error) => toast.error(e.message),
  })
  const removeDoc = useMutation({
    mutationFn: (documentId: string) => api.ai.removeExpertDocument(expert.id, documentId),
    onSuccess: onSaved,
    onError: (e: Error) => toast.error(e.message),
  })
  const exporting = useMutation({
    mutationFn: () => api.ai.exportExpert(expert.id),
    onSuccess: (blob) => download(blob, `expert-${fileStem(expert.name)}.json`),
    onError: (e: Error) => toast.error(e.message),
  })
  const remove = async () => {
    const ok = await askConfirm(
      publisher ? tr('Retirer le complément de {name} ?', { name: expert.name }) : tr('Supprimer l’expert {name} ?', { name: expert.name }),
      publisher
        ? tr('Vos consignes et vos documents pour cet expert sont effacés. L’expert fourni reste disponible.')
        : tr('Ses consignes et ses documents sont effacés. Exportez-le d’abord pour le garder.'),
      publisher ? tr('Retirer') : tr('Supprimer'),
    )
    if (!ok) return
    try {
      await api.ai.deleteExpert(expert.id)
      onDeleted()
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  const toggleTool = (name: string) =>
    setForm((f) => ({ ...f, tools: f.tools?.includes(name) ? f.tools.filter((t) => t !== name) : [...(f.tools ?? []), name] }))

  return (
    <div className="mt-3 flex flex-col gap-3">
      {!publisher && (
        <>
          <Field label={tr('Nom')}>{(id, d) => <Input id={id} aria-describedby={d} value={form.name ?? ''} onChange={(e) => setForm({ ...form, name: e.target.value })} />}</Field>
          <Field label={tr('Description')}>
            {(id, d) => <Input id={id} aria-describedby={d} value={form.description ?? ''} onChange={(e) => setForm({ ...form, description: e.target.value })} />}
          </Field>
        </>
      )}
      <Field
        label={publisher ? tr('Consignes de votre organisation') : tr('Consignes')}
        hint={publisher ? tr('Elles complètent celles de l’expert fourni, sans les remplacer.') : tr('Règles courtes : posture, ce qu’il regarde, comment il répond.')}
      >
        {(id, d) => (
          <Textarea id={id} aria-describedby={d} rows={5} maxLength={8000} className="resize-y" value={form.instructions ?? ''} onChange={(e) => setForm({ ...form, instructions: e.target.value })} />
        )}
      </Field>
      {!publisher && (
        <fieldset className="m-0 flex flex-col gap-1 border-0 p-0">
          <legend className="mb-1 font-semibold">{tr('Outils autorisés')}</legend>
          <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Toujours limités à ce que la personne peut voir.')}</span>
          <div className="grid gap-1 sm:grid-cols-2">
            {(tools.data ?? []).map((t) => (
              <label key={t.name} className="flex items-center gap-2" title={t.description}>
                <input type="checkbox" checked={form.tools?.includes(t.name) ?? false} onChange={() => toggleTool(t.name)} />
                {t.label}
              </label>
            ))}
          </div>
        </fieldset>
      )}
      <Field label={tr('Plafond de jetons par question')} hint={tr('Vide : {toLocaleString}.', { toLocaleString: expert.default_token_cap.toLocaleString(locale()) })}>
        {(id, d) => (
          <Input
            id={id}
            aria-describedby={d}
            type="number"
            min={5000}
            step={5000}
            value={form.token_cap ?? ''}
            onChange={(e) => setForm({ ...form, token_cap: e.target.value ? Number(e.target.value) : null })}
          />
        )}
      </Field>
      <Field
        label={tr('Modèle')}
        hint={tr('{v}. Un modèle plus puissant répond mieux aux questions difficiles, et coûte plus cher.', { v: advised ? tr('Vide : {advised}, conseillé pour cet expert', { advised }) : tr('Vide : celui de l’organisation{v}', { v: models.data?.default ? ` (${models.data.default})` : '' }) })}
      >
        {(id, d) => (
          <>
            <Input
              id={id}
              aria-describedby={d}
              list={`${id}-choix`}
              maxLength={120}
              placeholder={advised ? tr('{advised} (conseillé)', { advised }) : undefined}
              value={form.model ?? ''}
              onChange={(e) => setForm({ ...form, model: e.target.value.trim() })}
            />
            <datalist id={`${id}-choix`}>
              {(models.data?.choices ?? []).map((m) => (
                <option key={m} value={m} label={m === advised ? tr('{m} (conseillé)', { m }) : undefined} />
              ))}
            </datalist>
          </>
        )}
      </Field>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={form.active ?? true} onChange={(e) => setForm({ ...form, active: e.target.checked })} />{tr('Proposé dans l’assistant')}</label>
      <div className="flex flex-col gap-1">
        <span className="font-semibold">{tr('Documents de référence')}</span>
        {expert.documents.length === 0 && <span className="text-muted">{tr('Aucun. Texte, Markdown, Word ou PDF : seuls les passages utiles sont transmis.')}</span>}
        {expert.documents.map((doc) => (
          <div key={doc.id} className="flex items-center gap-2">
            <span className="min-w-0 flex-1 truncate" title={doc.title}>{doc.title}</span>
            <Button size="sm" variant="ghost" onClick={async () => (await askConfirm(tr('Retirer « {title} » ?', { title: doc.title }), tr('L’expert ne s’appuiera plus sur ce document. C’est définitif : il faudra le déposer à nouveau.'), tr('Retirer'))) && removeDoc.mutate(doc.id)}>{tr('Retirer')}</Button>
          </div>
        ))}
        <label className="w-fit cursor-pointer text-accent underline">{tr('Ajouter un document')}<input
            type="file"
            accept=".txt,.md,.docx,.pdf"
            className="sr-only"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) addDoc.mutate(f)
              e.target.value = ''
            }}
          />
        </label>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button variant="primary" size="sm" disabled={save.isPending} onClick={() => save.mutate()}>{tr('Enregistrer l’expert')}</Button>
        <Button variant="ghost" size="sm" disabled={exporting.isPending} onClick={() => exporting.mutate()}>{tr('Exporter')}</Button>
        <Button variant="ghost" size="sm" onClick={remove}>
          {publisher ? tr('Retirer le complément') : tr('Supprimer')}
        </Button>
      </div>
    </div>
  )
}
