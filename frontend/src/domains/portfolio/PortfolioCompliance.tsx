import { Suspense, lazy } from 'react'

import { useHidden } from '../../lib/modules'
import { useMe } from '../../lib/session'

const ComplianceCard = lazy(() => import('./ComplianceCard').then((m) => ({ default: m.ComplianceCard })))

/** Conformité du portefeuille au Panorama : son code ne se charge que si le module est ouvert (1.0.6) */
export function PortfolioCompliance(props: { ids: string[]; whole: boolean }) {
  const me = useMe().data
  const off = useHidden(me).has('compliance') || !me?.is_member
  return off ? null : <Suspense fallback={null}><ComplianceCard {...props} /></Suspense>
}
