import { useQuery } from '@tanstack/react-query'

import { api, type Dashboard } from '../../api'
import { MyLoadStrip } from '../../components/PersonLoad'
import { linkButton } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { tr } from '../../lib/i18n'
import { TeamOverload } from './DayBoard'

/**
 * Cartes au choix (0.4.3) : absentes tant que la personne ne les ajoute pas en personnalisant
 * son tableau de bord. Chacune ne lit que ce que l'écran d'origine lui montre déjà, et disparaît
 * quand elle n'a rien à dire.
 */
export function MyLoadCard() {
  return (
    <Card>
      <CardHeader title={tr('Ma charge')} />
      <MyLoadStrip />
    </Card>
  )
}

export function TeamOverloadCard({ teams, monthLabel, arbitrate }: { teams: NonNullable<Dashboard['teams']>; monthLabel: (iso: string) => string; arbitrate: boolean }) {
  return (
    <Card>
      <TeamOverload teams={teams} monthLabel={monthLabel} arbitrate={arbitrate} />
    </Card>
  )
}

export function TimeToValidateCard() {
  const q = useQuery({ queryKey: ['time', 'approvals'], queryFn: api.time.approvals })
  const n = q.data?.items.length ?? 0
  if (!n) return null
  return (
    <Card>
      <CardHeader
        title={tr('Temps à valider')}
        count={n}
        subtitle={tr('{n} semaine{s} envoyée{s} sur vos projets à temps validés', { n, s: n > 1 ? 's' : '' })}
        actions={<a className={linkButton('primary', 'sm')} href="#/temps/valider">{tr('Valider')}</a>}
      />
    </Card>
  )
}
