import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'

import { api, type ComplianceGate, type ComplianceItem, type ComplianceMode, type ComplianceScope, type ComplianceSettings, type ComplianceTemplate, type ComplianceTemplateInput, type Nis2Status } from '../../api'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { Detail } from '../../components/ui/Detail'
import { Checkbox, Input, Select } from '../../components/ui/Field'
import { askConfirm } from '../../components/ui/confirm'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'
import { NewTabHint } from '../../components/ui/NewTabHint'

const small = 'text-[length:var(--sl-text-small)]'
/** Test d'éligibilité de l'ANSSI (MesServicesCyber, simulateur NIS 2), vérifié le 29/11/2026. */
const NIS2_TEST_URL = 'https://messervices.cyber.gouv.fr/simulateur-nis2'

const NIS2: readonly (readonly [Nis2Status, string])[] = [
  ['essential', tr('Entité essentielle')],
  ['important', tr('Entité importante')],
  ['not_concerned', tr('Non concernée')],
  ['unknown', tr('À déterminer')],
]
const GATES: readonly (readonly [ComplianceGate, string])[] = [
  ['launch', tr('lancement')],
  ['closeout', tr('clôture')],
]
const MODES: readonly (readonly [ComplianceMode, string])[] = [
  ['warn', tr('avertir')],
  ['block', tr('bloquer')],
]
const SCOPES: readonly (readonly [ComplianceScope, string])[] = [
  ['all', tr('tous les projets')],
  ['digital', tr('projets numériques')],
  ['types', tr('types choisis')],
]
const label = <T extends string>(list: readonly (readonly [T, string])[], v: T) => list.find(([k]) => k === v)?.[1] ?? v
type ProjectTypeRef = ComplianceSettings['types'][number]
/** Portée lisible d'une check-list ; pour des types choisis, leurs noms vont dans le pli dessous (0.9.3). */
const scopeText = (t: ComplianceTemplate) => {
  if (t.scope === 'types' && t.type_ids.length === 0) return tr('aucun type, ne s’applique à aucun projet')
  return label(SCOPES, t.scope)
}

/**
 * Types visés d'une check-list (retour du propriétaire du 07/12, « A », 0.9.3) : un pli « Types visés
 * (n) », fermé dans la liste, ouvert dans l'éditeur ; la liste ne s'étale plus au téléphone.
 */
function TypesFold({ count, open = false, children }: { count: number; open?: boolean; children: ReactNode }) {
  return (
    <Detail bare label={tr('Types visés ({n})', { n: count })} defaultOpen={open} className={small}>
      {children}
    </Detail>
  )
}

/** Les types visés d'une check-list, dans la liste : le compte est celui des noms montrés. */
function AimedTypes({ ids, types }: { ids: string[]; types: ProjectTypeRef[] }) {
  const names = types.filter((x) => ids.includes(x.id)).map((x) => x.name)
  return (
    <TypesFold count={names.length}>
      <span className="text-muted">{names.join(', ')}</span>
    </TypesFold>
  )
}

const complianceSettingsQuery = { queryKey: ['admin', 'compliance'], queryFn: api.compliance.settings }

/**
 * Paramétrage › Conformité (0.5.3, L12 et NIS 2, vue 3) : statut NIS 2 de l'organisation,
 * check-lists des projets (modèles standard copiés au premier « Ajouter », puis modifiables),
 * types comptés comme numériques, référents conformité. Rien n'est ajouté d'office.
 */
export function CompliancePanel() {
  const qc = useQueryClient()
  const q = useQuery(complianceSettingsQuery)
  const [editing, setEditing] = useState<string | null>(null)
  const done = (next: ComplianceSettings) => {
    qc.setQueryData(complianceSettingsQuery.queryKey, next)
    void qc.invalidateQueries({ queryKey: ['compliance'] })
  }
  const nis2 = useMutation({ mutationFn: api.compliance.setNis2, onSuccess: done, onError: (e: Error) => toast.error(e.message) })
  const add = useMutation({
    mutationFn: api.compliance.addStandard,
    onSuccess: (next) => {
      done(next)
      toast.success(tr('Check-list ajoutée'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const s = q.data
  if (!s) return null
  const suggested = s.nis2_status === 'essential' || s.nis2_status === 'important'
  const nis2Missing = suggested && !s.standards.find((x) => x.key === 'nis2')?.added
  return (
    <div className="flex flex-col gap-5">
      <Card>
        <CardHeader title={tr('Statut NIS 2 de l’organisation')} subtitle={tr('Votre organisation au sens de NIS 2 (directive européenne sur la cybersécurité).')} />
        <fieldset className="m-0 flex flex-col gap-2 border-0 border-t border-line px-5 py-3">
          <legend className="sr-only">{tr('Statut NIS 2 de l’organisation')}</legend>
          <div className="flex flex-wrap gap-x-5 gap-y-1">
            {NIS2.map(([v, text]) => (
              <label key={v} className="flex items-center gap-2">
                <input type="radio" name="nis2" value={v} checked={s.nis2_status === v} disabled={nis2.isPending} onChange={() => nis2.mutate(v)} />
                {text}
              </label>
            ))}
          </div>
          <p className={`m-0 ${small} text-muted`}>
            {tr('Qui est concerné ? D’après le projet de loi adopté par l’Assemblée nationale le 17 novembre 2026, texte non définitif : communes de plus de 30 000 habitants, départements, régions, intercommunalités, SDIS, centres de gestion ; entreprises des secteurs visés.')}{' '}
            <a href={NIS2_TEST_URL} target="_blank" rel="noopener noreferrer">{tr('Test d’éligibilité de l’ANSSI (Agence nationale de la sécurité des systèmes d’information)')}<NewTabHint /></a>
          </p>
          {suggested && (
            <p className={`m-0 ${small}`}>
              {nis2Missing ? (
                <>
                  {tr('Entité essentielle ou importante : ajoutez la check-list NIS 2 des projets numériques.')}{' '}
                  <Button size="sm" variant="secondary" disabled={add.isPending} onClick={() => add.mutate('nis2')}>{tr('Ajouter la check-list NIS 2')}</Button>
                </>
              ) : null}{' '}
              {tr('Le modèle de projet « Mise en conformité NIS 2 » se choisit à la création d’un projet.')}
            </p>
          )}
        </fieldset>
      </Card>

      {s.enabled && (
        <Card>
          <CardHeader title={tr('Check-lists des projets')} subtitle={tr('Un modèle standard est copié dans l’organisation au premier « Ajouter », puis se modifie (points, porte, mode, portée). Rien n’est ajouté d’office.')} />
          <ul className="m-0 list-none border-t border-line p-0">
            {s.templates.length === 0 && <li className={`px-5 py-3 ${small} text-muted`}>{tr('Aucune check-list : ajoutez un modèle proposé ou créez la vôtre.')}</li>}
            {s.templates.map((t) =>
              editing === t.id ? (
                <li key={t.id} className="border-b border-line px-5 py-3">
                  <TemplateEditor template={t} types={s.types} onDone={(next) => { if (next) done(next); setEditing(null) }} />
                </li>
              ) : (
                <li key={t.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line px-5 py-2.5">
                  <div className="flex min-w-0 flex-[1_1_16rem] flex-col">
                    <span className="font-medium">
                      {t.name}
                      {!t.active && <span className={`ml-2 ${small} text-muted`}>{tr('inactive')}</span>}
                    </span>
                    <small className={`${small} text-muted`}>
                      {tr('{n} point{v} · porte : {gate} · {scope}', { n: t.items.length, v: t.items.length > 1 ? 's' : '', gate: label(GATES, t.gate), scope: scopeText(t) })}
                    </small>
                    {t.scope === 'types' && t.type_ids.length > 0 && <AimedTypes ids={t.type_ids} types={s.types} />}
                  </div>
                  <span className={small}>{tr('En cas de manque : {mode}', { mode: label(MODES, t.mode) })}</span>
                  <Button size="sm" variant="ghost" onClick={() => setEditing(t.id)} aria-label={tr('Modifier « {name} »', { name: t.name })}>{tr('Modifier')}</Button>
                </li>
              ),
            )}
            {editing === 'new' && (
              <li className="border-b border-line px-5 py-3">
                <TemplateEditor types={s.types} onDone={(next) => { if (next) done(next); setEditing(null) }} />
              </li>
            )}
          </ul>
          <div className="flex flex-wrap items-center gap-2 px-5 py-3">
            {s.standards.some((x) => !x.added) && <span className={small}>{tr('Modèles proposés :')}</span>}
            {s.standards
              .filter((x) => !x.added)
              .map((x) => (
                <Button key={x.key} size="sm" variant="secondary" title={tr(x.summary)} disabled={add.isPending} onClick={() => add.mutate(x.key)}>
                  {tr('Ajouter : {name}', { name: tr(x.name) })}
                </Button>
              ))}
            {editing !== 'new' && <Button size="sm" variant="ghost" onClick={() => setEditing('new')}>{tr('Créer une check-list')}</Button>}
          </div>
        </Card>
      )}

      {s.enabled && <DigitalTypes s={s} onDone={done} />}
      {s.enabled && <Referents s={s} onDone={done} />}
    </div>
  )
}

function DigitalTypes({ s, onDone }: { s: ComplianceSettings; onDone: (s: ComplianceSettings) => void }) {
  const [open, setOpen] = useState(false)
  const [ids, setIds] = useState<string[]>(s.types.filter((t) => t.digital).map((t) => t.id))
  const save = useMutation({ mutationFn: api.compliance.setDigitalTypes, onSuccess: (next) => { onDone(next); setOpen(false) }, onError: (e: Error) => toast.error(e.message) })
  const names = s.types.filter((t) => t.digital).map((t) => t.name)
  return (
    <Card>
      <CardHeader title={tr('Projets numériques')} subtitle={tr('Les check-lists « projets numériques » s’appliquent aux projets de ces types.')} />
      <div className="flex flex-col gap-2 border-t border-line px-5 py-3">
        {!open ? (
          <p className="m-0 flex flex-wrap items-center gap-x-3">
            <span>{names.length ? tr('Types comptés comme numériques : {names}', { names: names.join(', ') }) : tr('Aucun type compté comme numérique.')}</span>
            <button type="button" className="sl-link" onClick={() => setOpen(true)}>{tr('Choisir les types')}</button>
          </p>
        ) : (
          <form className="flex flex-col gap-2" onSubmit={(e) => { e.preventDefault(); save.mutate(ids) }}>
            <fieldset className="m-0 flex flex-wrap gap-x-5 gap-y-1 border-0 p-0">
              <legend className="sr-only">{tr('Types comptés comme numériques')}</legend>
              {s.types.map((t) => (
                <label key={t.id} className="flex items-center gap-2">
                  <input type="checkbox" checked={ids.includes(t.id)} onChange={(e) => setIds(e.target.checked ? [...ids, t.id] : ids.filter((x) => x !== t.id))} />
                  {t.name}
                </label>
              ))}
              {s.types.length === 0 && <span className={`${small} text-muted`}>{tr('Aucun type de projet dans les référentiels.')}</span>}
            </fieldset>
            <span className="flex gap-2">
              <Button size="sm" type="submit" variant="primary" disabled={save.isPending}>{tr('Enregistrer les types')}</Button>
              <Button size="sm" type="button" variant="ghost" onClick={() => setOpen(false)}>{tr('Annuler')}</Button>
            </span>
          </form>
        )}
      </div>
    </Card>
  )
}

function Referents({ s, onDone }: { s: ComplianceSettings; onDone: (s: ComplianceSettings) => void }) {
  const save = useMutation({ mutationFn: api.compliance.setReferents, onSuccess: onDone, onError: (e: Error) => toast.error(e.message) })
  const ids = s.people.filter((p) => p.referent).map((p) => p.user_id)
  const [pick, setPick] = useState('')
  const others = s.people.filter((p) => !p.referent)
  return (
    <Card>
      <CardHeader title={tr('Référents conformité')} subtitle={tr('Un référent coche les points des projets qu’il lit, sans autre droit d’écriture. Le responsable du projet les coche aussi.')} />
      <div className="flex flex-col gap-2 border-t border-line px-5 py-3">
        <ul className="m-0 flex list-none flex-wrap gap-2 p-0">
          {s.people
            .filter((p) => p.referent)
            .map((p) => (
              <li key={p.user_id} className="flex items-center gap-1 rounded-ui-sm bg-sunken px-2 py-0.5">
                {p.name}
                <button type="button" className="sl-link" aria-label={tr('Retirer {name} des référents', { name: p.name })} disabled={save.isPending} onClick={() => save.mutate(ids.filter((x) => x !== p.user_id))}>
                  {tr('retirer')}
                </button>
              </li>
            ))}
          {ids.length === 0 && <li className={`${small} text-muted`}>{tr('Aucun référent désigné.')}</li>}
        </ul>
        {others.length > 0 && (
          <form className="flex flex-wrap items-center gap-2" onSubmit={(e) => { e.preventDefault(); if (pick) save.mutate([...ids, pick]); setPick('') }}>
            <Select aria-label={tr('Personne à désigner')} className="max-w-[18rem]" value={pick} onChange={(e) => setPick(e.target.value)}>
              <option value="">{tr('Choisir une personne')}</option>
              {others.map((p) => (
                <option key={p.user_id} value={p.user_id}>{p.name}</option>
              ))}
            </Select>
            <Button size="sm" type="submit" variant="secondary" disabled={!pick || save.isPending}>{tr('Désigner')}</Button>
          </form>
        )}
      </div>
    </Card>
  )
}

const blank = (): ComplianceItem => ({ id: null, label: '', help: null, required: true, needs_document: false })

/** Éditeur d'une check-list : nom, porte, mode, portée, état et points. */
function TemplateEditor({ template, types, onDone }: { template?: ComplianceTemplate; types: ProjectTypeRef[]; onDone: (next?: ComplianceSettings) => void }) {
  const [t, setT] = useState<ComplianceTemplateInput>(() =>
    template
      ? { name: template.name, gate: template.gate, mode: template.mode, scope: template.scope, type_ids: [...template.type_ids], active: template.active, items: template.items.map((i) => ({ ...i })) }
      : { name: '', gate: 'launch', mode: 'warn', scope: 'all', type_ids: [], active: true, items: [blank()] },
  )
  const [error, setError] = useState<string | null>(null)
  const save = useMutation({
    mutationFn: (body: ComplianceTemplateInput) => (template ? api.compliance.updateTemplate(template.id, body) : api.compliance.addTemplate(body)),
    onSuccess: (next) => {
      toast.success(tr('Check-list enregistrée'))
      onDone(next)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const remove = useMutation({
    mutationFn: () => api.compliance.removeTemplate(template!.id),
    onSuccess: (next) => {
      toast.success(tr('Check-list supprimée'))
      onDone(next)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const setItem = (i: number, patch: Partial<ComplianceItem>) => setT({ ...t, items: t.items.map((x, j) => (j === i ? { ...x, ...patch } : x)) })
  const prefix = template?.id ?? 'nouvelle'
  return (
    <form
      className="flex flex-col gap-3"
      aria-label={template ? tr('Modifier « {name} »', { name: template.name }) : tr('Créer une check-list')}
      onSubmit={(e) => {
        e.preventDefault()
        const items = t.items.filter((x) => x.label.trim()).map((x) => ({ ...x, label: x.label.trim(), help: x.help?.trim() || null }))
        if (!t.name.trim()) return setError(tr('Donnez un nom à la check-list.'))
        if (items.length === 0) return setError(tr('Ajoutez au moins un point.'))
        if (t.scope === 'types' && t.type_ids.length === 0) return setError(tr('Choisissez au moins un type de projet'))
        setError(null)
        save.mutate({ ...t, name: t.name.trim(), type_ids: t.scope === 'types' ? t.type_ids : [], items })
      }}
    >
      <label className="flex flex-col gap-1">
        <span className={`${small} font-semibold`}>{tr('Nom')}</span>
        <Input value={t.name} maxLength={200} onChange={(e) => setT({ ...t, name: e.target.value })} />
      </label>
      <div className="flex flex-wrap gap-3">
        <label className="flex flex-col gap-1">
          <span className={`${small} font-semibold`}>{tr('Porte')}</span>
          <Select value={t.gate} onChange={(e) => setT({ ...t, gate: e.target.value as ComplianceGate })}>
            {GATES.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
          </Select>
        </label>
        <label className="flex flex-col gap-1">
          <span className={`${small} font-semibold`}>{tr('En cas de manque')}</span>
          <Select value={t.mode} onChange={(e) => setT({ ...t, mode: e.target.value as ComplianceMode })}>
            {MODES.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
          </Select>
        </label>
        <label className="flex flex-col gap-1">
          <span className={`${small} font-semibold`}>{tr('Portée')}</span>
          <Select value={t.scope} onChange={(e) => setT({ ...t, scope: e.target.value as ComplianceScope })}>
            {SCOPES.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
          </Select>
        </label>
        <label className="flex items-center gap-2 self-end pb-2">
          <input type="checkbox" checked={t.active} onChange={(e) => setT({ ...t, active: e.target.checked })} />
          {tr('Active')}
        </label>
      </div>
      {t.scope === 'types' && (
        <TypesFold count={t.type_ids.length} open>
          <fieldset className="m-0 flex flex-wrap gap-x-5 gap-y-1 border-0 p-0">
            <legend className="sr-only">{tr('Types de projet visés')}</legend>
            {types.map((x) => (
              <Checkbox key={x.id} label={x.name} checked={t.type_ids.includes(x.id)} onChange={(on) => setT({ ...t, type_ids: on ? [...t.type_ids, x.id] : t.type_ids.filter((id) => id !== x.id) })} />
            ))}
          </fieldset>
        </TypesFold>
      )}
      <fieldset className="m-0 flex flex-col gap-2 border-0 p-0">
        <legend className={`${small} mb-1 font-semibold`}>{tr('Points')}</legend>
        {t.items.map((item, i) => (
          <div key={item.id ?? `n${i}`} className="flex flex-wrap items-center gap-2 rounded-ui-sm bg-sunken p-2">
            <Input aria-label={tr('Point {n}', { n: i + 1 })} id={`${prefix}-point-${i}`} className="min-w-0 flex-[1_1_16rem]" value={item.label} maxLength={300} placeholder={tr('Libellé du point')} onChange={(e) => setItem(i, { label: e.target.value })} />
            <Input aria-label={tr('Aide du point {n}', { n: i + 1 })} className="min-w-0 flex-[1_1_12rem]" value={item.help ?? ''} maxLength={500} placeholder={tr('Aide (facultatif)')} onChange={(e) => setItem(i, { help: e.target.value })} />
            <label className={`flex items-center gap-1 ${small}`}>
              <input type="checkbox" checked={item.required} onChange={(e) => setItem(i, { required: e.target.checked })} />
              {tr('Obligatoire')}
            </label>
            <label className={`flex items-center gap-1 ${small}`}>
              <input type="checkbox" checked={item.needs_document} onChange={(e) => setItem(i, { needs_document: e.target.checked })} />
              {tr('Pièce attendue')}
            </label>
            <button type="button" className={`sl-link ${small}`} aria-label={tr('Retirer le point {n}', { n: i + 1 })} onClick={() => setT({ ...t, items: t.items.filter((_, j) => j !== i) })}>
              {tr('retirer')}
            </button>
          </div>
        ))}
        <span>
          <Button size="sm" type="button" variant="ghost" onClick={() => setT({ ...t, items: [...t.items, blank()] })}>{tr('Ajouter un point')}</Button>
        </span>
      </fieldset>
      {error && <p role="alert" className={`m-0 ${small} text-danger`}>{error}</p>}
      <p className={`m-0 ${small} text-muted`}>{tr('Un point déjà coché garde son libellé sur le projet : changer le modèle ne réécrit pas l’historique.')}</p>
      <span className="flex flex-wrap gap-2">
        <Button size="sm" type="submit" variant="primary" disabled={save.isPending}>{tr('Enregistrer le modèle')}</Button>
        <Button size="sm" type="button" variant="ghost" onClick={() => onDone()}>{tr('Annuler')}</Button>
        {template && (
          <Button
            size="sm"
            type="button"
            variant="danger"
            className="ml-auto"
            disabled={remove.isPending}
            onClick={async () => {
              if (await askConfirm(tr('Supprimer « {name} » ?', { name: template.name }), tr('Les projets gardent les points déjà cochés, avec leur libellé. Pour garder la check-list sans effet, décochez plutôt « Active ».'))) remove.mutate()
            }}
          >
            {tr('Supprimer')}
          </Button>
        )}
      </span>
    </form>
  )
}
