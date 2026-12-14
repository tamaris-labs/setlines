import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type FormEvent } from 'react'
import { api, type AiSettingsInput } from '../../api'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { Field, Input, Select } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

const providerOptions = [
  ['none', tr('Aucune IA')],
  ['anthropic', tr('Anthropic (Claude)')],
  ['openai', tr('API compatible OpenAI (OpenAI, Mistral, Albert, Ollama, vLLM…)')],
] as const

export function AiSettingsPanel() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['ai-settings'], queryFn: api.ai.settings })
  const [form, setForm] = useState<AiSettingsInput>({ enabled: false, provider: 'none' })
  const [key, setKey] = useState('')
  useEffect(() => {
    const s = query.data
    if (s) setForm({ enabled: s.enabled, provider: s.provider, base_url: s.base_url, model: s.model, web_search: s.web_search ?? false, actions: s.actions ?? [] })
  }, [query.data])
  const save = useMutation({
    mutationFn: (body: AiSettingsInput) => api.ai.saveSettings(body),
    onSuccess: (s) => {
      qc.setQueryData(['ai-settings'], s)
      qc.invalidateQueries({ queryKey: ['ai-status'] })
      qc.invalidateQueries({ queryKey: ['onboarding'] })
      setKey('')
      toast.success(s.enabled ? tr('IA activée') : tr('Réglages enregistrés'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const test = useMutation({
    mutationFn: api.ai.test,
    onSuccess: (r) => (r.ok ? toast.success(r.message) : toast.error(r.message)),
    onError: (e: Error) => toast.error(e.message),
  })
  const s = query.data
  if (!s) return <p className="m-0 text-muted">{tr('Chargement…')}</p>

  const submit = (e: FormEvent) => {
    e.preventDefault()
    save.mutate({ ...form, api_key: key.trim() || undefined })
  }
  const p = form.provider

  return (
    <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr] [&>*]:min-w-0">
      <Card>
        <CardHeader
          title={tr('Fournisseur d’IA')}
          subtitle={s.source === 'installation' ? tr('Réglage de l’installation, en attendant celui de l’organisation.') : s.updated_by ? tr('Modifié par {updated_by}', { updated_by: s.updated_by }) : undefined}
          actions={s.enabled ? <Badge tone="calm">{tr('Activée')}</Badge> : <Badge>{tr('Désactivée')}</Badge>}
        />
        <form onSubmit={submit} className="flex flex-col gap-4 px-5 py-4">
          <Field label={tr('Fournisseur')}>
            {(id, d) => (
<Select id={id} aria-describedby={d} value={p} onChange={(e) => setForm({ ...form, provider: e.target.value as AiSettingsInput['provider'] })}>
              {providerOptions.map(([v, t]) => (
                <option key={v} value={v}>
                  {t}
                </option>
              ))}
            </Select>
)}
          </Field>
          {p === 'openai' && (
            <Field label={tr('Adresse de l’API')} hint={tr('Par exemple http://localhost:11434/v1 pour un modèle hébergé chez vous avec Ollama.')}>
              {(id, d) => (
<Input id={id} aria-describedby={d} value={form.base_url ?? ''} onChange={(e) => setForm({ ...form, base_url: e.target.value })} placeholder="https://…/v1" />
)}
            </Field>
          )}
          {p !== 'none' && (
            <>
              <Field label={tr('Modèle')} hint={p === 'anthropic' ? tr('Vide : claude-sonnet-5-5.') : tr('Nom du modèle chez ce fournisseur.')}>
                {(id, d) => (
<Input id={id} aria-describedby={d} value={form.model ?? ''} onChange={(e) => setForm({ ...form, model: e.target.value })} placeholder={p === 'anthropic' ? 'claude-sonnet-5-5' : 'mistral-small'} />
)}
              </Field>
              <Field
                label={tr('Clé d’API')}
                hint={
                  !s.secret_ready
                    ? tr('Le serveur n’a pas de clé de chiffrement (SETLINE_SECRET_KEY) : une clé ne peut pas être enregistrée.')
                    : s.has_key
                      ? tr('Une clé est enregistrée, chiffrée. Laissez vide pour la garder.')
                      : tr('Chiffrée en base, jamais réaffichée.')
                }
              >
                {(id, d) => (
<Input id={id} aria-describedby={d} type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} placeholder={s.has_key ? tr('•••••••• (enregistrée)') : p === 'openai' ? tr('Facultative pour un modèle local') : 'sk-ant-…'} />
)}
              </Field>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={form.enabled} onChange={(e) => setForm({ ...form, enabled: e.target.checked })} />{tr('Activer les assistants pour toute l’organisation')}</label>
              {p === 'anthropic' && (
                <label className="flex items-start gap-2">
                  <input type="checkbox" className="mt-1" checked={form.web_search ?? false} onChange={(e) => setForm({ ...form, web_search: e.target.checked })} />
                  <span>{tr('Les experts peuvent proposer une recherche web')}<span className="block text-[length:var(--sl-text-small)] text-muted">{tr('Proposée seulement quand leurs données et leur référentiel ne suffisent pas, lancée si la personne l’accepte, exécutée chez Anthropic et tracée au journal. Chaque recherche est facturée par Anthropic en plus des jetons.')}</span>
                  </span>
                </label>
              )}
              <fieldset className="m-0 flex flex-col gap-2 border-0 p-0">
                <legend className="mb-1 font-semibold">{tr('Ce que l’assistant peut faire')}</legend>
                <label className="flex items-start gap-2">
                  <input type="radio" name="ai-mode" className="mt-1" checked={(form.actions ?? []).length === 0} onChange={() => setForm({ ...form, actions: [] })} />
                  <span>{tr('Lecture seule')}<span className="block text-[length:var(--sl-text-small)] text-muted">{tr('Il lit et répond ; il peut seulement proposer une action RIDA, créée si la personne la valide.')}</span></span>
                </label>
                <label className="flex items-start gap-2">
                  <input type="radio" name="ai-mode" className="mt-1" checked={(form.actions ?? []).length > 0} onChange={() => setForm({ ...form, actions: (s.action_modules ?? []).map((m) => m.key) })} />
                  <span>{tr('Lecture et propositions d’actions')}<span className="block text-[length:var(--sl-text-small)] text-muted">{tr('Il propose des changements (décaler des tâches, programmer un copil, inscrire un risque…) ; chacun est vérifié avec les droits de la personne, qui valide une ligne ou le lot. Rien n’est écrit sans elle, et chaque écriture est tracée au journal du projet.')}</span></span>
                </label>
                {(form.actions ?? []).length > 0 && (
                  <div className="ml-6 flex flex-col gap-1.5">
                    {(s.action_modules ?? []).map((m) => (
                      <label key={m.key} className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={(form.actions ?? []).includes(m.key)}
                          onChange={(e) => {
                            const now = form.actions ?? []
                            setForm({ ...form, actions: e.target.checked ? [...now, m.key] : now.filter((k) => k !== m.key) })
                          }}
                        />
                        {tr(m.label)}
                      </label>
                    ))}
                  </div>
                )}
              </fieldset>
            </>
          )}
          <div className="flex flex-wrap gap-2">
            <Button type="submit" variant="primary" disabled={save.isPending}>{tr('Enregistrer le fournisseur')}</Button>
            {s.enabled && (
              <Button variant="secondary" disabled={test.isPending} onClick={() => test.mutate()}>
                {test.isPending ? tr('Test…') : tr('Tester la connexion')}
              </Button>
            )}
            {s.has_key && s.source === 'organisation' && (
              <Button variant="ghost" onClick={() => save.mutate({ ...form, clear_key: true })}>{tr('Effacer la clé')}</Button>
            )}
          </div>
        </form>
      </Card>
      <Card className="flex flex-col gap-3 px-5 py-4">
        <h2 className="m-0 text-[length:var(--sl-card-title)] font-display-style">{tr('Ce que l’IA peut voir')}</h2>
        <ul className="m-0 flex flex-col gap-2 pl-5 text-muted">
          <li>{tr('Elle agit avec l’identité de la personne qui la sollicite, par les mêmes fonctions que les écrans : un projet invisible, un montant ou un risque masqué le restent.')}</li>
          <li>{tr('Aucune mémoire côté serveur : chaque question repart de ce que la personne peut lire.')}</li>
          <li>{tr('Elle propose ; rien n’est créé ni modifié sans validation.')}</li>
          <li>{tr('Chaque question et chaque lecture sont tracées au journal.')}</li>
          <li>
            {s.remote
              ? tr('Les questions et les données lues partent chez {provider_label}. Pour que rien ne sorte, choisissez un modèle hébergé chez vous.', { provider_label: s.provider_label })
              : tr('Avec un modèle hébergé chez vous, aucune donnée ne sort de l’installation.')}
          </li>
        </ul>
      </Card>
    </div>
  )
}

