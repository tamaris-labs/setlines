import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Suspense, useId, type ReactNode } from 'react'

import { api } from '../../api'
import { cn } from '../../lib/cn'
import { PRESET_LABEL, SIZE_HINT, USAGE_HINT, USAGE_LABEL, toggleModule, usageSwitches, type Preset, type Usage } from '../../lib/modules'
import { ProMark } from '../../components/ui/ProMark'
import { ProCard } from './ProCard'
import { Badge } from '../../components/ui/Badge'
import { Card, CardHeader } from '../../components/ui/Card'
import { toast } from '../../components/ui/toast'
import { ToggleButton } from '../../components/ui/ToggleButton'
import { useMe } from '../../lib/session'
import { tr } from '../../lib/i18n'
import { Detail } from '../../components/ui/Detail'

/** Libellés des modules dans la langue de l'écran ; ceux du serveur restent en français. */
const MODULE_LABEL: Record<string, string> = {
  map: tr('Panorama'),
  peak: tr('Arbitrage (capacité des équipes)'),
  plan: tr('Plan pluriannuel'),
  scoring: tr('Notation des demandes et des projets en cours (critères et score)'),
  planning: tr('Planning détaillé (Gantt des tâches)'),
  planning_multi: tr('Gantt multi-projets (plusieurs projets sur un planning, en lecture)'),
  work: tr('Travail : Kanban, lots et Mon travail'),
  sprints: tr('Sprints et stories (Scrum)'),
  time: tr('Temps passés'),
  teams: tr('Équipes : travail, charge et absences'),
  instances: tr('Instances : séances, décisions, actions'),
  procurement: tr('Achats et marchés'),
  budget_detail: tr('Budget détaillé : lignes, commandes, factures'),
  governance: tr('Gouvernance : comités, qualité des données, bénéfices attendus'),
}

const GROUP_LABEL = { pilotage: tr('Pilotage'), gestion: tr('Gestion de projets'), commun: tr('Communs aux deux') } as const

/** Une carte de choix : usage ou taille */
function Choice({ label, hint, current, disabled, onPick, children, reason }: { label: string; hint: string; current: boolean; disabled: boolean; onPick: () => void; children?: ReactNode; reason?: string }) {
  return (
    <ToggleButton
      variant="tile"
      pressed={current}
      blocked={disabled}
      describedBy={reason}
      onPressedChange={() => onPick()}
      className={cn('flex flex-col gap-1.5 rounded-ui border p-4 text-left transition-colors', current ? 'border-accent bg-accent-soft' : cn('border-line bg-surface', !disabled && 'hover:bg-sunken'))}
    >
      <span className="flex items-center gap-2 font-semibold">
        {label} {current && <Badge tone="accent">{tr('actuel')}</Badge>}
      </span>
      <span className="text-[length:var(--sl-text-small)] text-muted">{hint}</span>
      {children}
    </ToggleButton>
  )
}

/**
 * Fonctions de l'organisation : l'usage d'abord (lot EA : Projets, Pilotage seul, Complet,
 * soit les interrupteurs Pilotage et Gestion de projets), puis la taille (lot V), puis module
 * par module. Masquer ne supprime aucune donnée et ne change aucun droit : le module quitte les
 * menus et les onglets.
 */
export function ModulesPanel({ options = {} }: { options?: Record<string, ReactNode> }) {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['modules'], queryFn: api.modules.get })
  const set = useMutation({
    mutationFn: api.modules.set,
    onSuccess: (m) => {
      qc.setQueryData(['modules'], m)
      qc.invalidateQueries({ queryKey: ['me'], exact: true })
      toast.success(tr('Fonctions : {USAGE_LABEL} · {v}', { USAGE_LABEL: USAGE_LABEL[m.usage], v: m.size ? PRESET_LABEL[m.size] : tr('personnalisé') }))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const demo = Boolean(useMe().data?.demo_organisation)
  // Raison des cartes et cases figées en démonstration, reliée à chacune (0.9.2, mineur du panel)
  const demoNote = useId()
  const reason = demo ? demoNote : undefined
  const m = q.data
  if (!m) return null
  const hidden = new Set(m.hidden)
  const unlicensed = new Set(m.unlicensed ?? [])
  const busy = set.isPending || demo
  return (
    <div className="flex flex-col gap-5">
      <Card>
        <CardHeader title={tr('Taille')} subtitle={tr('Celle de votre organisation : elle règle ce qui est proposé au départ. Rien n’est supprimé, vous pouvez ajouter ce qui manque, module par module.')} />
        <div className="grid gap-3 p-5 pt-0 lg:grid-cols-3">
          {(Object.keys(SIZE_HINT) as Preset[]).map((p) => (
            <Choice key={p} label={PRESET_LABEL[p]} hint={SIZE_HINT[p]} current={m.size === p} disabled={busy} reason={reason} onPick={() => set.mutate({ size: p })} />
          ))}
        </div>
      </Card>
      <Card>
        <CardHeader
          title={tr('Usage de l’organisation')}
          subtitle={tr('Pilotage du portefeuille, gestion des projets, ou les deux. Rien n’est supprimé, aucun droit ne change : on change d’avis à tout moment. Le paramétrage d’une fonction masquée se masque avec elle.')}
        />
        {demo && (
          <p id={demoNote} className="m-0 mx-5 mb-4 rounded-ui-sm bg-sunken px-3 py-2 text-muted">{tr('Démonstration partagée : ce réglage changerait l’écran de tous les visiteurs. Essayez les réglages pour vous seul depuis le menu de votre compte, « Essayer un réglage ».')}</p>
        )}
        <div className="grid gap-3 p-5 pt-0 lg:grid-cols-3">
          {(Object.keys(USAGE_LABEL) as Usage[]).map((u) => {
            const s = usageSwitches(u)
            return (
              <Choice key={u} label={USAGE_LABEL[u]} hint={USAGE_HINT[u]} current={m.usage === u} disabled={busy} reason={reason} onPick={() => set.mutate(s)}>
                <span className="flex flex-wrap gap-1.5">
                  <Badge tone={s.pilotage ? 'calm' : 'neutral'}>{s.pilotage ? tr('Pilotage actif') : tr('Pilotage masqué')}</Badge>
                  <Badge tone={s.gestion ? 'calm' : 'neutral'}>{s.gestion ? tr('Gestion de projets active') : tr('Gestion de projets masquée')}</Badge>
                </span>
              </Choice>
            )
          })}
        </div>
      </Card>
      <Card>
        <CardHeader
          title={tr('Module par module')}
          subtitle={tr('{USAGE_LABEL} · {v}. Au moins un module de pilotage ou de gestion de projets reste affiché.', { USAGE_LABEL: USAGE_LABEL[m.usage], v: m.size ? tr('taille {size}', { size: PRESET_LABEL[m.size] }) : tr('réglage personnalisé') })}
        />
        {(Object.keys(GROUP_LABEL) as (keyof typeof GROUP_LABEL)[]).map((g) => (
          <section key={g} aria-label={GROUP_LABEL[g]}>
            <h3 className="m-0 border-t border-line bg-sunken px-5 py-2 text-[length:var(--sl-text-small)] font-semibold text-muted">{GROUP_LABEL[g]}</h3>
            <ul className="m-0 flex list-none flex-col p-0">
              {(m.groups[g] ?? []).map((id) => {
                const shown = !hidden.has(id)
                // Le dernier module affiché des deux usages ne se masque pas
                const locked = shown && toggleModule(hidden, id, false) === null
                // Fonction Pro que la licence n'ouvre pas : non cochable, renvoi à la carte du bas
                const closed = unlicensed.has(id)
                return (
                  <li key={id} className="border-t border-line px-5 py-2.5">
                    <label className="flex items-center gap-3">
                      <input
                        type="checkbox"
                        checked={shown && !closed}
                        disabled={busy || locked || closed}
                        aria-describedby={reason}
                        onChange={(e) => {
                          const next = toggleModule(hidden, id, e.target.checked)
                          if (next) set.mutate({ hidden: [...next] })
                        }}
                      />
                      {MODULE_LABEL[id] ?? tr(m.modules[id])}
                      {m.pro.includes(id) && <ProMark />}
                      {!m.sizes[id]?.includes(m.size ?? m.declared_size ?? 'portefeuille') && m.sizes[id]?.[0] && <span className="text-[length:var(--sl-text-small)] text-muted">{tr('proposé dès la taille {size}', { size: PRESET_LABEL[m.sizes[id][0] as Preset] })}</span>}
                      {closed && <span className="text-[length:var(--sl-text-small)] text-muted">{tr('licence Pro : voir « Version Pro », plus bas')}</span>}
                      {locked && <span className="text-[length:var(--sl-text-small)] text-muted">{tr('(dernier module affiché)')}</span>}
                    </label>
                    {/* Options repliées sous « Régler » (P6, 0.7.3) : la liste des fonctions se lit d'un coup d'œil */}
                    {shown && options[id] && (
                      <Detail label={tr('Régler')} defaultOpen={false} bare className="mt-1">
                        <div role="group" aria-label={tr('Options de {name}', { name: MODULE_LABEL[id] ?? tr(m.modules[id]) })} className="flex flex-col gap-4 border-l-2 border-line pl-4">
                          {options[id]}
                        </div>
                      </Detail>
                    )}
                  </li>
                )
              })}
            </ul>
          </section>
        ))}
      </Card>
      <CalendarSetting demo={demo} />
      <Suspense fallback={null}>
        <ProCard />
      </Suspense>
    </div>
  )
}

/**
 * Abonnement aux agendas (lot DL) : permis par défaut ; une organisation dont la politique
 * l'interdit le coupe. Couper ne supprime aucun lien : ils répondent « introuvable » jusqu'à ce
 * qu'on le rétablisse.
 */
function CalendarSetting({ demo }: { demo: boolean }) {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['calendar-setting'], queryFn: api.agenda.setting })
  const set = useMutation({
    mutationFn: api.agenda.setSetting,
    onSuccess: (s) => {
      qc.setQueryData(['calendar-setting'], s)
      qc.invalidateQueries({ queryKey: ['calendar-feed'] })
      toast.success(s.enabled ? tr('Abonnement aux agendas permis') : tr('Abonnement aux agendas coupé'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const s = q.data
  if (!s) return null
  return (
    <Card>
      <CardHeader title={tr('Agendas synchronisés')} subtitle={tr('Chacun peut abonner son Outlook, Google Agenda ou Apple Calendrier à un lien personnel, en lecture seule, qui ne contient que ce qu’il peut lire.')} />
      <div className="flex flex-col gap-2 px-5 py-4">
        <label className="flex items-center gap-3">
          <input type="checkbox" checked={s.enabled} disabled={set.isPending || demo} onChange={(e) => set.mutate(e.target.checked)} />{tr('Permettre l’abonnement aux agendas')}</label>
        <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('{feeds} lien{v} actif{v2}. Couper l’abonnement rend tous les liens inopérants sans les supprimer ; le rétablir les rouvre.', { feeds: s.feeds, v: s.feeds > 1 ? 's' : '', v2: s.feeds > 1 ? 's' : '' })}</p>
      </div>
    </Card>
  )
}
