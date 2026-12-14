import { useQuery } from '@tanstack/react-query'

import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { useMobile } from '../../lib/breakpoint'
import { tr } from '../../lib/i18n'
import { perimeterSubtitle, perimeterTitle, seeWhole, weekLead } from '../../lib/week'
import { DecisionList, Lead, SinceLastWeek, WeatherSpread, WeekProjectList, WhyThese, useSector, weekQuery, wholeButton } from './WeekViews'

/**
 * Vue du périmètre d'un décideur (A1, E18 ; passe de design 0.3.0, § 4) : la délégation d'un élu
 * (public) ou le périmètre d'un dirigeant (entreprise), nommé en titre ; une phrase d'état, la
 * répartition, la liste avec « Depuis la semaine dernière », « Pourquoi ces N ? » et le retour au
 * portefeuille entier. Pas d'entrée de menu : elle s'ouvre depuis l'accueil et le portefeuille.
 * L'élu garde la vue de toute la collectivité (choix du 24/11) : ce n'est qu'une mise en avant.
 */
export function PerimeterPage() {
  const sector = useSector()
  const q = useQuery(weekQuery('mine'))
  const mobile = useMobile()
  if (!q.data)
    return (
      <QueryState query={q} shape="block" fallback={tr('Le périmètre ne s’est pas chargé.')}>
        {() => null}
      </QueryState>
    )
  const w = q.data
  const title = perimeterTitle(w)
  const subtitle = perimeterSubtitle(w)
  const whole = (
    <a href="#/" className={wholeButton}>
      {seeWhole(sector)}
    </a>
  )
  const decisionsTitle = sector === 'private' ? tr('Arbitrages en attente') : tr('Décisions à prendre')
  return (
    <div className="flex flex-col gap-5">
      {/* Au téléphone, le bouton irait dans la barre du haut et y couperait le titre : il passe en pied */}
      <ScreenHeader title={title} actions={mobile ? undefined : whole} />
      {/* Au téléphone, le titre de la barre du haut est générique : le périmètre se nomme en tête (C1) */}
      <p className="m-0 font-semibold text-ink lg:hidden">{title}</p>
      {subtitle && <p className="m-0 text-muted">{subtitle}</p>}
      <Lead parts={weekLead(w, sector)} />
      <WeatherSpread weather={w.weather} />
      <SinceLastWeek w={w} />
      <section aria-label={title} className="flex flex-col gap-1">
        <WeekProjectList projects={w.projects} />
        <WhyThese w={w} sector={sector} />
      </section>
      {w.decisions.length > 0 && (
        <section className="flex flex-col gap-2">
          <h2 className="m-0 text-[length:var(--sl-card-title)] font-display-style">{decisionsTitle}</h2>
          <DecisionList decisions={w.decisions} more={w.decisions_pending - w.decisions.length} />
        </section>
      )}
      {mobile && whole}
    </div>
  )
}
