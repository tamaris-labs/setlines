import type { ProjectDetail, ProjectPatch } from '../../api'
import { IconPicker } from '../../components/Marks'
import { MethodControl } from '../../components/MethodControl'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Detail } from '../../components/ui/Detail'
import { EditableDate, EditableNumber, EditableSelect, EditableText } from '../../components/ui/Editable'
import { Initials } from '../../components/ui/Initials'
import { visibilityLabel, visibilityMeaning } from '../../lib/access'
import { day } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { methodName } from '../../lib/method'
import { ProjectSites } from './ProjectSites'
import { SettingsGroup } from './SettingsGroup'
import { SponsorControl } from './SponsorControl'
import { CodeMark } from '../../components/ui/CodeMark'

const statuses = [
  ['active', tr('Actif')],
  ['suspended', tr('Suspendu')],
  ['stopped', tr('Arrêté')],
  ['done', tr('Terminé')],
] as const
const kindLabel = { program: tr('Programme'), project: tr('Projet'), subproject: tr('Sous-projet') } as const

/**
 * Réglages qu'un module coupé rend inutiles (P4, 0.6.5) : plan pluriannuel, rang, sites et saisie
 * des temps ne paraissent que si leur module est actif, ou si une valeur existe déjà.
 */
export function sheetFields(p: Pick<ProjectDetail, 'plan_tier' | 'rank' | 'time_required' | 'time_validation'>, hidden: Set<string>, isProgram: boolean) {
  return {
    plan: !hidden.has('plan') || Boolean(p.plan_tier),
    rank: p.rank !== null && !hidden.has('map'),
    sites: !hidden.has('map'),
    time: !isProgram && (!hidden.has('time') || Boolean(p.time_required) || Boolean(p.time_validation)),
  }
}

/**
 * Fiche du projet, dans ses paramètres (rc.27 ; P4, 0.6.5). En tête l'essentiel : nom, chef de
 * projet, statut, visibilité, méthode, commanditaire, description et objectif. Le reste sous
 * « Détailler », ouvert par défaut.
 */
export function ProjectSheet({
  p,
  edit,
  isProgram,
  hidden,
  admin,
  member,
  types,
  save,
  guarded,
  launch,
  setRank,
  canRank,
}: {
  p: ProjectDetail
  edit: boolean
  isProgram: boolean
  hidden: Set<string>
  admin: boolean
  member: boolean
  types: (readonly [string, string])[]
  save: (body: ProjectPatch, label: string) => unknown
  guarded: (body: ProjectPatch, label: string) => unknown
  launch: () => unknown
  setRank: (value: number) => void
  canRank: boolean
}) {
  const show = sheetFields(p, hidden, isProgram)
  const primary = p.themes.find((t) => t.is_primary)
  return (
    <div className="flex flex-col">
      <SettingsGroup title={tr('Essentiel')}>
        <EditableText
          label={tr('Nom du projet')}
          value={p.name}
          className="basis-full text-[1.4em] leading-tight font-display-style"
          disabled={!edit}
          onSave={(name) => name && save({ name }, tr('Nom modifié'))}
        />
        <span className="flex items-center gap-1 text-muted">
          {tr('Responsable :')}
          <Initials name={p.manager} size={22} className="ml-1" />
          <EditableText label={tr('Chef de projet')} value={p.manager ?? ''} placeholder={tr('À désigner')} className="text-ink" disabled={!edit} onSave={(manager) => void guarded({ manager: manager || null }, tr('Responsable modifié'))} />
        </span>
        {p.status === 'draft' ? (
          <span className="flex items-center gap-2">
            <Badge tone="swell">{tr('En préparation')}</Badge>
            <Button size="sm" variant="primary" onClick={() => void launch()}>{tr('Lancer le projet')}</Button>
          </span>
        ) : (
          <EditableSelect label={tr('Statut')} value={p.status} options={statuses} disabled={!edit} onSave={(status) => void guarded({ status }, tr('Statut modifié'))} />
        )}
        {edit ? (
          <EditableSelect
            label={tr('Visibilité')}
            value={p.visibility}
            options={[
              ['open', visibilityLabel.open],
              ['restricted', visibilityLabel.restricted],
              ['confidential', visibilityLabel.confidential],
            ]}
            onSave={(visibility) => void guarded({ visibility }, tr('Visibilité : {toLowerCase}', { toLowerCase: visibilityLabel[visibility].toLowerCase() }))}
          />
        ) : (
          p.visibility !== 'open' && <Badge>{visibilityLabel[p.visibility]}</Badge>
        )}
        <span className="sr-only">{visibilityMeaning[p.visibility]}</span>
        <MethodControl projectId={p.id} method={p.method} admin={admin} onConvert={(method) => save({ method }, tr('Méthode convertie : {v}', { v: methodName(method) }))} />
        {!isProgram && <SponsorControl project={p} edit={edit} />}
        <EditableText
          label={tr('Description et objectif')}
          multiline
          maxLength={2000}
          value={p.objective ?? ''}
          images={{ kind: 'project', id: p.id }}
          placeholder={edit ? tr('Ajouter la description et l\'objectif du projet en une ou deux phrases') : tr('Description et objectif non renseignés')}
          className="basis-full max-w-3xl"
          disabled={!edit}
          onSave={(objective) => save({ objective: objective || null }, tr('Description et objectif modifiés'))}
        />
      </SettingsGroup>
      <div className="border-t border-line px-5 py-2">
        <Detail label={tr('Plus de réglages')} defaultOpen={!edit}>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
            <Badge tone="accent">{kindLabel[p.kind]}</Badge>
            <IconPicker value={p.icon} label={p.name} disabled={!edit} onPick={(icon) => save({ icon }, icon ? tr('Icône modifiée') : tr('Icône retirée'))} />
            {member && show.sites && <ProjectSites projectId={p.id} name={p.name} edit={edit} />}
            {p.portfolio && (
              <span>
                {p.portfolio.org_unit?.name} · <CodeMark code={p.portfolio.code} />{p.portfolio.name}
              </span>
            )}
            {types.length > 0 && p.type_id && (
              <EditableSelect label={tr('Type')} value={p.type_id} options={types} disabled={!edit} onSave={(type_id) => save({ type_id }, tr('Type modifié'))} />
            )}
            {show.plan &&
              (edit ? (
                <EditableSelect
                  label={tr('Place dans le plan pluriannuel')}
                  value={p.plan_tier ?? ''}
                  options={[
                    ['', tr('Hors plan')],
                    ['flagship', tr('Projet phare')],
                    ['structural', tr('Structurant')],
                  ]}
                  onSave={(tier) => save({ plan_tier: tier || null }, tier ? tr('Plan : {v}', { v: tier === 'flagship' ? tr('projet phare') : 'structurant' }) : tr('Retiré du plan'))}
                />
              ) : (
                p.plan_tier && <Badge tone="accent">{p.plan_tier === 'flagship' ? tr('Projet phare') : tr('Structurant')}</Badge>
              ))}
            {show.rank && p.rank !== null && (
              <Badge tone="outline" className="gap-1 font-normal">
                {tr('Rang')}
                <EditableNumber label={tr('Rang dans le portefeuille')} value={p.rank} min={1} disabled={!canRank} onSave={setRank} className="font-data font-semibold" />
              </Badge>
            )}
            {/* Date butoir d'un programme (0.6.6) : visible remplie, ou pour qui la règle */}
            {isProgram && (edit || p.deadline) && (
              <span className="flex items-center gap-1">
                {tr('Date butoir')}
                <EditableDate label={tr('Date butoir du programme')} value={p.deadline ?? null} display={p.deadline ? day(p.deadline) : tr('à fixer')} disabled={!edit} onSave={(deadline) => save({ deadline }, tr('Date butoir modifiée'))} />
                {edit && p.deadline && (
                  <Button size="word" variant="link" onClick={() => save({ deadline: null }, tr('Date butoir retirée'))}>{tr('Retirer')}</Button>
                )}
              </span>
            )}
            {primary && <Badge>{tr('{name} · principal', { name: primary.name })}</Badge>}
            {p.themes
              .filter((t) => !t.is_primary)
              .map((t) => (
                <Badge key={t.id}>{t.name}</Badge>
              ))}
          </div>
          {show.time && (
            <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
              <label className="flex items-center gap-2 text-muted">
                <input
                  type="checkbox"
                  checked={Boolean(p.time_required)}
                  onChange={(e) => save({ time_required: e.target.checked }, e.target.checked ? tr('Saisie des temps obligatoire') : tr('Saisie des temps facultative'))}
                />
                {tr('Saisie des temps obligatoire')}
              </label>
              {/* Temps validés (0.4.3) : proposé une fois la saisie obligatoire, pour rester simple ailleurs */}
              {!hidden.has('time') && (p.time_required || p.time_validation) && (
                <label className="flex items-center gap-2 text-muted" title={tr('Chacun envoie sa semaine, le responsable la valide ; une semaine envoyée ne change plus.')}>
                  <input
                    type="checkbox"
                    disabled={!edit}
                    checked={Boolean(p.time_validation)}
                    onChange={(e) => save({ time_validation: e.target.checked }, e.target.checked ? tr('Temps validés par le responsable') : tr('Temps sans validation'))}
                  />
                  {tr('Temps validés par le responsable')}
                </label>
              )}
              {edit && p.time_validation && <a href="#/temps/valider" className="sl-link">{tr('Temps à valider')}</a>}
            </div>
          )}
        </Detail>
      </div>
    </div>
  )
}
