import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type CrossRisk, type CrossRiskTarget, type PortfolioRisk, type RiskCategory, type RiskState, type RiskStrategy, type RiskZone } from '../../api'
import { cn } from '../../lib/cn'
import { day } from '../../lib/format'
import { projectPath } from '../../lib/router'
import {
  cellAt,
  countsByZone,
  criticality,
  inCell,
  placeSentence,
  sameCell,
  zoneLabel,
  zoneOf,
  ZONES,
  type Cell,
} from '../../lib/risks'
import { MatrixFrame, RiskClassFields, RiskLevelFields, RiskResidualFields, ZoneBadge, zoneFill, zoneText } from '../../components/RisksPanel'
import { AddRow } from '../../components/ui/AddRow'
import { Badge } from '../../components/ui/Badge'
import { CodeMark } from '../../components/ui/CodeMark'
import { Button } from '../../components/ui/Button'
import { ToggleButton } from '../../components/ui/ToggleButton'
import { Card, CardHeader } from '../../components/ui/Card'
import { FormShell } from '../../components/ui/FormShell'
import { FoldButton, useFold } from '../../components/ui/Fold'
import { DESKTOP_FOLD_LIMIT } from '../../lib/fold'
import { Field, Input, Select } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import type { Issue } from '../../lib/apiError'
import { tr } from '../../lib/i18n'
import { plainText } from '../../lib/richText'

/**
 * Risques du portefeuille (rc.7, lot R3) : la matrice consolidée des projets lisibles.
 * Chaque case donne un nombre ; un clic liste ses risques (projet, porteur, action). Un projet
 * confidentiel vu d'en haut est compté, jamais nommé : l'API ne le liste pas. Les risques
 * transverses (rc.10, lot R4), posés sur une direction ou un portefeuille, sont comptés et listés
 * avec les autres, marqués « Transverse », et se créent ou se modifient d'ici.
 */
export function PortfolioRiskMatrix() {
  const query = useQuery({ queryKey: ['risks', 'matrix'], queryFn: api.risk.matrix })
  const [cell, setCell] = useState<Cell | null>(null)
  const [zone, setZone] = useState<RiskZone | null>(null)
  const [form, setForm] = useState<CrossRisk | 'new' | null>(null)
  const targets = query.data?.cross_targets ?? []
  // Le détail d'un risque transverse (pour le modifier) : la liste de ceux que la personne voit
  const cross = useQuery({ queryKey: ['cross-risks'], queryFn: () => api.crossRisk.list(), enabled: Boolean(query.data?.cross) })
  const openCross = (id: string) => {
    const r = cross.data?.find((x) => x.id === id)
    if (r?.can_edit) setForm(r)
  }
  const m = query.data
  if (query.isPending) return null
  if (query.isError || !m) return null
  const zones = countsByZone(m.cells)
  const shown = inCell(m.risks, cell).filter((r) => !zone || r.zone === zone)
  const hiddenHere = cell ? (cellAt(m.cells, cell)?.hidden ?? 0) : zone ? m.cells.filter((c) => c.zone === zone).reduce((s, c) => s + c.hidden, 0) : m.hidden
  return (
    <Card className="lg:col-span-2">
      <CardHeader
        title={tr('Risques du portefeuille')}
        count={m.total}
        help={tr('{total} risque{v} ouvert{v2} sur {projects} projet{v3}{v4}, matrice probabilité × impact. Une case liste ses risques.', { total: m.total, v: m.total > 1 ? 's' : '', v2: m.total > 1 ? 's' : '', projects: m.projects, v3: m.projects > 1 ? 's' : '', v4: m.cross ? tr(', dont {cross} transverse{v}', { cross: m.cross, v: m.cross > 1 ? 's' : '' }) : '' })}
      />
      {form && <CrossRiskForm risk={form === 'new' ? null : form} targets={targets} onClose={() => setForm(null)} />}
      {m.total === 0 ? (
        <p className="m-0 px-5 py-4 text-muted">{tr('Aucun risque ouvert dans les projets que vous voyez.')}</p>
      ) : (
        <div className="grid grid-cols-1 gap-x-8 gap-y-5 p-5 lg:grid-cols-[minmax(0,22rem)_minmax(0,1fr)] [&>*]:min-w-0">
          <div className="hidden lg:block">
            <MatrixFrame label={tr('Matrice consolidée des risques ouverts')}>
              {(c) => {
                const data = cellAt(m.cells, c)
                const count = data?.count ?? 0
                const z = zoneOf(criticality(c.probability, c.impact))
                const active = sameCell(cell, c)
                return (
                  <ToggleButton
                    variant="tile"
                    pressed={active}
                    disabled={count === 0}
                    onPressedChange={() => {
                      setZone(null)
                      setCell(active ? null : c)
                    }}
                    label={tr('{placeSentence} : {count} risque{v}{v2}', { placeSentence: placeSentence(c.probability, c.impact), count, v: count > 1 ? 's' : '', v2: active ? tr('. Retirer le filtre') : count ? tr('. Lister') : '' })}
                    className={cn(
                      'flex size-full flex-col items-center justify-center rounded-ui-sm border',
                      // Revue du design (0.1.18, règle 6) : une case vide n'a ni teinte ni libellé
                      count === 0 ? 'cursor-default bg-sunken/50 text-muted' : [zoneFill[z], zoneText[z]],
                      active ? 'border-ink' : 'border-transparent',
                    )}
                    title={zoneLabel[z]}
                  >
                    {count > 0 && <span className="font-data text-[length:var(--sl-card-title)] font-semibold">{count}</span>}
                  </ToggleButton>
                )
              }}
            </MatrixFrame>
          </div>
          <div className="flex flex-col gap-3">
            <div className="flex flex-wrap gap-1.5 lg:hidden" role="group" aria-label={tr('Risques ouverts par zone')}>
              {/* Du plus critique au plus faible, sans les zones vides : la rangée tient à l'écran */}
              {[...ZONES].reverse().filter((z) => zones[z] > 0 || zone === z).map((z) => (
                <ToggleButton
                  key={z}
                  variant="tile"
                  pressed={zone === z}
                  onPressedChange={() => {
                    setCell(null)
                    setZone(zone === z ? null : z)
                  }}
                  className={cn('inline-flex min-h-[var(--sl-target-min)] items-center gap-1 rounded-full border px-2.5', zoneFill[z], zoneText[z], zone === z ? 'border-ink' : 'border-line')}
                >
                  {zoneLabel[z]} <span className="font-data">{zones[z]}</span>
                </ToggleButton>
              ))}
            </div>
            <p className={cn('m-0 text-muted', !cell && !zone && 'max-lg:hidden')}>
              {cell ? placeSentence(cell.probability, cell.impact) : zone ? tr('Zone {toLowerCase}', { toLowerCase: zoneLabel[zone].toLowerCase() }) : tr('Tous les risques ouverts, du plus critique au moins critique')}
              {hiddenHere > 0 && tr(' · dont {hiddenHere} d\'un projet confidentiel, compté{v} sans être listé{v2}', { hiddenHere, v: hiddenHere > 1 ? 's' : '', v2: hiddenHere > 1 ? 's' : '' })}
            </p>
            <RiskList key={`${zone}-${cell?.probability}-${cell?.impact}`} fold risks={shown.slice(0, 30)} onCross={openCross} editable={new Set((cross.data ?? []).filter((r) => r.can_edit).map((r) => r.id))} />
            {shown.length > 30 && <p className="m-0 text-muted">{tr('Les 30 plus critiques sur {length} : choisissez une case ou une zone pour les autres.', { length: shown.length })}</p>}
          </div>
        </div>
      )}
      {/* Ligne « Ajouter… » en fin de carte (0.8.3) : au téléphone aussi (« A », 05/12) */}
      {targets.length > 0 && <AddRow label={tr('Ajouter un risque transverse')} onSelect={() => setForm('new')} />}
    </Card>
  )
}

const scopeWord = { direction: 'direction', portfolio: 'portefeuille' } as const

function RiskList({ risks, onCross, editable, fold }: { risks: PortfolioRisk[]; onCross?: (id: string) => void; editable?: Set<string>; fold?: boolean }) {
  // Au téléphone, les trois premiers puis « Voir les N autres » (retour du 1er novembre)
  // Sur ordinateur, les six premiers (retour du 1er novembre, puis #149 : l'accueil restait long)
  const f = useFold(risks, fold ? undefined : Infinity, fold ? DESKTOP_FOLD_LIMIT : undefined)
  return (
    <>
    <ul className="m-0 list-none p-0">
      {f.shown.map((r) => {
        const transverse = r.scope === 'direction' || r.scope === 'portfolio'
        const body = (
          <>
            <span className="flex flex-wrap items-center gap-2">
              <ZoneBadge zone={r.zone} value={r.criticality} />
              {transverse && <Badge tone="accent">{tr('Transverse')}</Badge>}
              <CodeMark code={r.code} fixed />
              <span className="font-medium">{r.label}</span>
            </span>
            <span className="text-[length:var(--sl-text-small)] text-muted">
              {transverse ? `${scopeWord[r.scope as 'direction' | 'portfolio']} ${r.target ?? ''}` : <><CodeMark code={r.project_code} />{r.project}</>} · {r.owner ?? tr('sans porteur')}
              <span className="max-lg:hidden">
                {r.action ? ` · ${plainText(r.action)}` : ''}
                {r.due_date ? ` · ${day(r.due_date, false)}` : ''}
              </span>
            </span>
          </>
        )
        const row = 'flex w-full flex-col gap-0.5 py-2.5 text-left text-ink no-underline hover:bg-sunken/60'
        return (
          <li key={r.id} className="border-t border-line first:border-t-0">
            {!transverse && r.project_id ? (
              <a href={`${projectPath(r.project_id)}?onglet=risques`} className={row}>
                {body}
              </a>
            ) : onCross && editable?.has(r.id) ? (
              <button type="button" className={row} onClick={() => onCross(r.id)} aria-label={tr('Modifier le risque transverse {label}', { label: r.label })}>
                {body}
              </button>
            ) : (
              <div className={cn(row, 'hover:bg-transparent')}>{body}</div>
            )}
          </li>
        )
      })}
    </ul>
    <FoldButton {...f} />
    </>
  )
}

const num = (v: string) => (v ? Number(v) : null)

/** Risque transverse : posé sur une direction ou un portefeuille (pilotage et administration). */
function CrossRiskForm({ risk, targets, onClose }: { risk: CrossRisk | null; targets: CrossRiskTarget[]; onClose: () => void }) {
  const qc = useQueryClient()
  const [v, setV] = useState({
    target: risk ? `${risk.scope}:${risk.target_id}` : targets[0] ? `${targets[0].scope}:${targets[0].id}` : '',
    label: risk?.label ?? '',
    probability: String(risk?.probability ?? 2),
    impact: String(risk?.impact ?? 2),
    owner_id: risk?.owner?.id ?? '',
    category: risk?.category ?? '',
    strategy: risk?.strategy ?? '',
    state: risk?.state ?? 'identified',
    action: risk?.action ?? '',
    due_date: risk?.due_date ?? '',
    residual_probability: risk?.residual_probability ? String(risk.residual_probability) : '',
    residual_impact: risk?.residual_impact ? String(risk.residual_impact) : '',
  })
  const [scope, targetId] = v.target.split(':') as ['direction' | 'portfolio', string]
  const owners = useQuery({ queryKey: ['cross-risk-owners', v.target], queryFn: () => api.crossRisk.owners(scope, targetId), enabled: Boolean(targetId) })
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value })
  const partial = Boolean(v.residual_probability) !== Boolean(v.residual_impact)
  const brut = criticality(Number(v.probability), Number(v.impact))
  const validate = (): Issue[] => [
    ...(v.label.trim().length < 2 ? [{ field: 'label', text: tr('Le risque est à renseigner (deux caractères au moins)') }] : []),
    ...(!targetId ? [{ field: 'target_id', text: tr('La direction ou le portefeuille est à choisir') }] : []),
    ...(partial ? [{ field: v.residual_probability ? 'residual_impact' : 'residual_probability', text: tr('Probabilité et impact résiduels vont ensemble') }] : []),
  ]
  const [closing, setClosing] = useState(false)
  const body = () => ({
    label: v.label.trim(),
    probability: Number(v.probability),
    impact: Number(v.impact),
    residual_probability: num(v.residual_probability),
    residual_impact: num(v.residual_impact),
    owner_id: v.owner_id || null,
    category: (v.category || null) as RiskCategory | null,
    strategy: (v.strategy || null) as RiskStrategy | null,
    state: v.state as RiskState,
    action: v.action.trim() || null,
    due_date: v.due_date || null,
  })
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ['risks', 'matrix'] })
    qc.invalidateQueries({ queryKey: ['cross-risks'] })
  }
  const submit = async () => {
    const r = risk ? await api.crossRisk.patch(risk.id, body()) : await api.crossRisk.add({ ...body(), scope, target_id: targetId })
    refresh()
    toast.success(risk ? tr('Risque transverse modifié') : tr('Risque transverse ajouté'))
    return r
  }
  const close = async () => {
    if (!risk) return
    setClosing(true)
    try {
      const r = await api.crossRisk.patch(risk.id, { closed: true })
      refresh()
      toast.success(tr('Risque transverse clos : {label}', { label: r.label }))
      onClose()
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setClosing(false)
    }
  }
  return (
    <FormShell
      variant="side"
      onClose={onClose}
      title={risk ? tr('Modifier le risque transverse') : tr('Nouveau risque transverse')}
      description={tr('Risques : un risque d\'une direction ou d\'un portefeuille, pas d\'un seul projet.')}
      validate={validate}
      onSubmit={submit}
      submitLabel={risk ? tr('Enregistrer le risque') : tr('Ajouter le risque')}
      pending={closing}
      extra={risk ? <Button variant="ghost" busy={closing} onClick={() => void close()}>{tr('Clore le risque')}</Button> : undefined}
    >
      <Field name="target_id" label={tr('Direction ou portefeuille')}>
        {(id, hint, invalid) => (
          <Select id={id} aria-describedby={hint} aria-invalid={invalid} value={v.target} onChange={set('target')} disabled={Boolean(risk)}>
            {risk && !targets.some((t) => `${t.scope}:${t.id}` === v.target) && <option value={v.target}>{risk.target}</option>}
            {targets.map((t) => (
              <option key={`${t.scope}:${t.id}`} value={`${t.scope}:${t.id}`}>
                {t.scope === 'direction' ? tr('Direction') : tr('Portefeuille')} · {t.name}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <Field name="label" label={tr('Risque')} required>{(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} value={v.label} onChange={set('label')} maxLength={300} aria-required placeholder={tr('Fournisseur unique, réglementation, compétences rares…')} />}</Field>
      <RiskLevelFields v={v} set={set} />
      <p className="m-0 flex flex-wrap items-center gap-2 text-muted">{tr('Criticité')}{' '}<ZoneBadge zone={zoneOf(brut)} value={brut} />
      </p>
      <RiskClassFields v={v} set={set} owners={owners} current={risk?.owner} />
      <Field name="action" label={tr('Action prévue')}>{(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} value={v.action} onChange={set('action')} maxLength={1000} placeholder={tr('Préciser l\'action')} />}</Field>
      <Field name="due_date" label={tr('Échéance de l\'action')}>{(id, hint, invalid) => <Input id={id} type="date" aria-describedby={hint} aria-invalid={invalid} value={v.due_date} onChange={set('due_date')} className="w-auto" />}</Field>
      <RiskResidualFields v={v} set={set} partial={false} />
    </FormShell>
  )
}

/** Tableau de bord direction et pilote : « Risques les plus critiques » (dix au plus). */
export function TopRisks({ risks }: { risks: PortfolioRisk[] }) {
  return (
    <Card>
      <CardHeader title={tr('Risques les plus critiques')} subtitle={tr('Les dix risques ouverts les plus critiques de votre périmètre (Risques).')} />
      {risks.length === 0 ? (
        <p className="m-0 px-5 py-4 text-muted">{tr('Aucun risque ouvert dans votre périmètre.')}</p>
      ) : (
        <div className="px-5 py-1">
          <RiskList fold risks={risks} />
        </div>
      )}
    </Card>
  )
}
