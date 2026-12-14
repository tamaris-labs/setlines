import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type LineupOptions, type RequestInput, type Urgency } from '../../api'
import { Detail } from '../../components/ui/Detail'
import { Field, Input, Select, Textarea } from '../../components/ui/Field'
import { FormGrid, FormShell } from '../../components/ui/FormShell'
import { RichTextEditor } from '../../components/ui/RichTextEditor'
import { toast } from '../../components/ui/toast'
import type { Issue } from '../../lib/apiError'
import { formatCode } from '../../lib/codes'
import { tr } from '../../lib/i18n'
import { requestPath, urgencyLabel } from '../../lib/lineup'
import { plainText } from '../../lib/richText'

/**
 * Déposer une demande (P2, 0.6.5) : panneau latéral, la file reste visible à côté. En tête, ce
 * qui sert à instruire : titre, besoin, bénéfice attendu, urgence, Direction (préremplie depuis
 * le profil) et échéance ; le reste sous « Détailler ». Direction, échéance et bénéfice peuvent
 * attendre : la demande porte alors la pastille « à compléter » et ne s'instruit pas encore.
 */
export function RequestForm({
  open,
  onOpenChange,
  options,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  options: LineupOptions
}) {
  const qc = useQueryClient()
  // Direction pré-remplie (E21) : celle de la personne, qu'elle peut changer
  const empty: RequestInput = { title: '', need: '', benefits: '', urgency: 'normal', org_unit_id: options.my_org_unit_id ?? undefined }
  const [form, setForm] = useState<RequestInput>(empty)
  // Pièces jointes dès le dépôt (E21) : envoyées dans les échanges de la demande une fois déposée
  const [files, setFiles] = useState<File[]>([])
  const set = (patch: Partial<RequestInput>) => setForm((f) => ({ ...f, ...patch }))
  const send = async () => {
    const r = await api.requests.submit({
      ...form,
      benefits: form.benefits || null,
      org_unit_id: form.org_unit_id || null,
      portfolio_id: form.portfolio_id || null,
      type_id: form.type_id || null,
      theme_id: form.theme_id || null,
      desired_date: form.desired_date || null,
    })
    qc.invalidateQueries({ queryKey: ['requests'] })
    // Première demande en cours : « Demandes » passe en troisième bouton de la barre du bas (0.7.4)
    qc.invalidateQueries({ queryKey: ['me'] })
    toast.success(tr('Demande {code} déposée', { code: formatCode('request', r.number) ?? '' }))
    let failed = 0
    for (const f of files) {
      try {
        await api.threads.upload('request', r.id, f)
      } catch {
        failed += 1
      }
    }
    if (failed) toast.error(tr('{n} fichier(s) non joint(s) : ajoutez-les depuis la fiche.', { n: failed }))
    setFiles([])
    setForm(empty)
    window.location.hash = requestPath(r.id)
  }
  // Minimums annoncés et expliqués au champ (audit rc.17, U07) : l'erreur vient d'un essai d'envoi,
  // jamais pendant la frappe
  const needLeft = 10 - plainText(form.need).trim().length
  const validate = (): Issue[] => {
    const issues: Issue[] = []
    if (form.title.trim().length < 3) issues.push({ field: 'title', text: tr('Le titre demande au moins 3 caractères') })
    if (needLeft > 0) issues.push({ field: 'need', text: tr('Encore {v} caractère{v2} au moins pour décrire le besoin', { v: needLeft, v2: needLeft > 1 ? 's' : '' }) })
    return issues
  }
  return (
    <FormShell
      variant="side"
      open={open}
      onClose={() => onOpenChange(false)}
      title={tr('Nouvelle demande')}
      description={tr("Décrivez le besoin, pas la solution : l'instruction s'occupera du comment.")}
      validate={validate}
      onSubmit={send}
      submitLabel={tr('Déposer la demande')}
    >
      <Field
        name="title"
        label={tr('Titre')}
        required
        hint={tr('Au moins 3 caractères, en quelques mots : « Climatisation de la salle serveurs »')}
      >
        {(id, hint, invalid) => (
          <Input
            id={id}
            aria-describedby={hint}
            aria-required
            aria-invalid={invalid}
            value={form.title}
            maxLength={200}
            onChange={(e) => set({ title: e.target.value })}
          />
        )}
      </Field>
      <Field
        name="need"
        label={tr('Le besoin')}
        required
        hint={tr('Au moins 10 caractères : ce qui pose problème aujourd\'hui, pour qui, depuis quand')}
      >
        {(id, hint, invalid) => (
          <RichTextEditor
            id={id}
            aria-describedby={hint}
            aria-required
            aria-invalid={invalid}
            rows={4}
            value={form.need}
            onChange={(need) => set({ need })}
          />
        )}
      </Field>
      <Field name="benefits" label={tr('Bénéfices attendus')} hint={tr('Gain de temps, économie, service rendu : vous pourrez les chiffrer ensuite sur la demande')}>
        {(id, hint) => (
          <Textarea id={id} aria-describedby={hint} rows={2} maxLength={5000} value={form.benefits ?? ''} onChange={(e) => set({ benefits: e.target.value })} />
        )}
      </Field>
      <FormGrid>
        <Field name="urgency" label={tr('Urgence')}>
          {(id) => (
            <Select id={id} value={form.urgency} onChange={(e) => set({ urgency: e.target.value as Urgency })}>
              {(['low', 'normal', 'high', 'critical'] as const).map((u) => (
                <option key={u} value={u}>
                  {urgencyLabel[u]}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field name="desired_date" label={tr('Échéance souhaitée')}>
          {(id) => <Input id={id} type="date" value={form.desired_date ?? ''} onChange={(e) => set({ desired_date: e.target.value })} />}
        </Field>
        {options.org_units.length > 0 && (
          <Field name="org_unit_id" label={tr('Direction qui porte le besoin')}>
            {(id) => (
              <Select id={id} value={form.org_unit_id ?? ''} onChange={(e) => set({ org_unit_id: e.target.value })}>
                <option value="">—</option>
                {options.org_units.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.name}
                  </option>
                ))}
              </Select>
            )}
          </Field>
        )}
      </FormGrid>
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
        {tr('Direction, échéance et bénéfices peuvent attendre : la demande sera « à compléter » et ne passera en instruction qu’une fois complétée.')}
      </p>
      <Detail>
        <FormGrid>
          {options.portfolios.length > 0 && (
            <Field name="portfolio_id" label={tr('Portefeuille visé')} hint={tr('Il désigne qui instruira')}>
              {(id, hint) => (
                <Select id={id} aria-describedby={hint} value={form.portfolio_id ?? ''} onChange={(e) => set({ portfolio_id: e.target.value })}>
                  <option value="">{tr('Je ne sais pas')}</option>
                  {options.portfolios.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                      {p.org_unit ? ` (${p.org_unit.name})` : ''}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          )}
          {options.types.length > 0 && (
            <Field name="type_id" label={tr('Type de projet')}>
              {(id) => (
                <Select id={id} value={form.type_id ?? ''} onChange={(e) => set({ type_id: e.target.value })}>
                  <option value="">—</option>
                  {options.types.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          )}
          {options.themes.length > 0 && (
            <Field name="theme_id" label={tr('Thème')}>
              {(id) => (
                <Select id={id} value={form.theme_id ?? ''} onChange={(e) => set({ theme_id: e.target.value })}>
                  <option value="">—</option>
                  {options.themes.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          )}
        </FormGrid>
        <Field label={tr('Pièces jointes')} hint={tr('Devis, photos, documents. Vous pourrez en ajouter ensuite sur la fiche.')}>
          {(id, hint) => (
            <div className="flex flex-col gap-1">
              <input id={id} aria-describedby={hint} type="file" multiple onChange={(e) => setFiles(Array.from(e.target.files ?? []))} className="text-ink" />
              {files.length > 0 && <span className="text-muted">{files.map((f) => f.name).join(', ')}</span>}
            </div>
          )}
        </Field>
      </Detail>
    </FormShell>
  )
}
