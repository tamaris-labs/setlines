import { useQuery } from '@tanstack/react-query'

import { api, type Weather } from '../../api'
import { toHandle } from '../../lib/attention'
import { cn } from '../../lib/cn'
import { expectedProgress, nextMilestone, plannedToDate } from '../../lib/expected'
import { day, daysBetween, euros, localToday, pct } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { useHidden } from '../../lib/modules'
import { consolidatedWeather, expectedOfProgramme, totalBudget, totalCommitted, weightedProgress } from '../../lib/portfolio'
import { leadText, projectLead } from '../../lib/projectLead'
import { planPath, projectPath } from '../../lib/router'
import { useMe } from '../../lib/session'
import { withHashParam } from '../../lib/sheetParam'
import { linkButton } from '../../components/ui/Button'
import { CodeMark, CodedName } from '../../components/ui/CodeMark'
import { Dialog, DialogContent } from '../../components/ui/Dialog'
import { HandleSub } from '../../components/HandleSub'
import { WeatherIcon } from '../../components/WeatherIcon'

const toneText = { calm: 'text-calm', swell: 'text-swell', rough: 'text-rough' } as const

/**
 * Aperçu d'un projet depuis la liste (revue du design, 0.1.18) : son état dans un volet, sans
 * quitter la liste ; ↑ et ↓ passent au projet voisin. Le volet lit la fiche par la même route que
 * l'écran du projet : un projet que la personne ne peut pas lire reste introuvable, les montants
 * et les risques suivent ses droits.
 */
export function ProjectPeek({ id, ids, onClose }: { id: string | null; /** Projets de la liste, dans l'ordre affiché */ ids: string[]; onClose: () => void }) {
  const hidden = useHidden(useMe().data)
  const q = useQuery({ queryKey: ['project', id], queryFn: () => api.project.get(id as string), enabled: Boolean(id), retry: false })
  const p = q.data
  const leaf = Boolean(p && p.children.length === 0)
  const projection = useQuery({ queryKey: ['projection', id], queryFn: () => api.projection(id as string), enabled: Boolean(p && leaf && p.status === 'active') })
  const move = (step: number) => {
    const at = id ? ids.indexOf(id) : -1
    const next = ids[at + step]
    if (at < 0 || !next) return
    // Le projet voisin remplace l'aperçu dans l'adresse : « Retour » ferme le volet d'un coup
    window.history.replaceState(window.history.state, '', withHashParam(window.location.hash, 'apercu', next))
    window.dispatchEvent(new HashChangeEvent('hashchange'))
  }

  const today = p?.attention?.today ?? localToday()
  const weather: Weather | null = !p || p.status === 'draft' ? null : leaf ? p.weather : consolidatedWeather(p)
  const progress = p ? (leaf ? p.progress : weightedProgress(p)) : 0
  const whole = projection.data && projection.data.scope !== 'visible' ? projection.data : null
  const items = p && !p.access.vendor_view ? toHandle(p, today) : []
  const lead = p
    ? projectLead({
        weather,
        progress,
        expected: leaf ? plannedToDate(p.status === 'active' ? expectedProgress(p.start_date, p.end_date, today) : null, projection.data) : p.status === 'active' ? expectedOfProgramme(p, today) : null,
        end: p.end_date,
        forecastEnd: whole?.forecast_end,
        slipDays: whole?.slip_days,
        toHandle: items.length,
        late: items.filter((i) => i.late).length,
      })
    : []
  const next = p ? nextMilestone(p.milestones) : null
  const planned = p ? (leaf ? (p.budget_planned ?? 0) : (totalBudget(p) ?? 0)) : 0
  const committed = p ? (leaf ? (p.budget_committed ?? 0) : totalCommitted(p)) : 0

  return (
    <Dialog open={Boolean(id)} onOpenChange={(o) => !o && onClose()}>
      <DialogContent side title={p?.name ?? (q.isError ? tr('Projet introuvable') : tr('Chargement…'))}>
        <div
          className="flex flex-col gap-4"
          onKeyDown={(e) => {
            if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return
            e.preventDefault()
            move(e.key === 'ArrowDown' ? 1 : -1)
          }}
        >
          {q.isError && <p className="m-0 text-muted">{tr('Ce projet est introuvable.')}</p>}
          {p && (
            <>
              <p className="m-0 text-muted">{[p.manager, p.portfolio?.org_unit?.name, p.portfolio?.name].filter(Boolean).join(' · ')}</p>
              <p className="m-0 text-[length:var(--sl-panel-title)] leading-snug font-medium">
        {/* Le libellé n'est pas lu sur un paragraphe (aria-prohibited-attr) : texte réservé aux lecteurs d'écran, le reste est visuel */}
        <span className="sr-only">{leadText(lead)}</span>
                {lead.map((part, i) => (
                  <span key={i} aria-hidden="true" className={part.tone ? toneText[part.tone] : undefined}>
                    {part.weather && (
                      <span className="mr-1.5 inline-block align-[-0.1em]">
                        <WeatherIcon weather={part.weather} size={20} />
                      </span>
                    )}
                    {part.text.startsWith(',') ? part.text : `${i ? ' ' : ''}${part.text}`}
                  </span>
                ))}
              </p>
              <dl className="m-0 grid grid-cols-3 gap-3 border-y border-line py-3">
                <div className="flex flex-col">
                  <dd className="m-0 font-data text-[length:var(--sl-card-title)] font-semibold">{pct(progress)}</dd>
                  <dt className="text-[length:var(--sl-text-min)] text-muted">{tr('avancement')}</dt>
                </div>
                {p.access.can_see_amounts && planned > 0 && (
                  <div className="flex flex-col">
                    <dd className="m-0 font-data text-[length:var(--sl-card-title)] font-semibold">{euros(committed)}</dd>
                    <dt className="text-[length:var(--sl-text-min)] text-muted">{tr('engagés sur {planned}', { planned: euros(planned) })}</dt>
                  </div>
                )}
                {next && (
                  <div className="flex flex-col">
                    <dd className={cn('m-0 font-data text-[length:var(--sl-card-title)] font-semibold', next.overdue && 'text-rough')}>{day(next.due_date, false)}</dd>
                    <dt className="text-[length:var(--sl-text-min)] text-muted">
                      <CodeMark code={next.code} />{next.name} · {next.overdue ? tr('en retard') : tr('dans {n} j', { n: daysBetween(today, next.due_date) })}
                    </dt>
                  </div>
                )}
              </dl>
              {items.length > 0 && (
                <section aria-label={tr('Ce qui coince')} className="flex flex-col">
                  <h3 className="m-0 border-b border-line pb-2 text-[length:var(--sl-card-title)] font-display-style">
                    {tr('Ce qui coince')} <span className="font-data text-[length:var(--sl-text-min)] font-normal text-muted">{items.length}</span>
                  </h3>
                  {items.slice(0, 4).map((i) => (
                    <a key={i.key} href={i.href} className="sl-row flex-col gap-0! text-ink no-underline hover:bg-sunken/60">
                      <span className={cn('text-[length:var(--sl-text-small)] font-semibold', i.tone === 'rough' ? 'text-rough' : 'text-swell')}>{i.what}</span>
                      <CodedName code={i.code} name={i.title} fixed lines={2} className="sl-row-title" />
                      <HandleSub item={i} />
                    </a>
                  ))}
                  {items.length > 4 && <span className="sl-row-sub pt-2">{tr('et {n} autres dans la fiche', { n: items.length - 4 })}</span>}
                </section>
              )}
              <div className="flex flex-wrap gap-2">
                <a href={projectPath(p.id)} className={linkButton('primary', 'sm')}>
                  {tr('Ouvrir la fiche')}
                </a>
                {leaf && p.has_plan && !hidden.has('planning') && (
                  <a href={planPath(p.id)} className={linkButton('secondary', 'sm')}>
                    {tr('Planning')}
                  </a>
                )}
              </div>
              {ids.length > 1 && <p className="m-0 text-[length:var(--sl-text-min)] text-muted max-lg:hidden">{tr('↑ ↓ : projet voisin de la liste')}</p>}
            </>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
