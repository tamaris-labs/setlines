import type { ReactNode } from 'react'

import type { ProjectDetail } from '../../api'
import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'
import { FoldText } from '../../components/ui/Fold'
import { Initials } from '../../components/ui/Initials'
import { methodName } from '../../lib/method'

const statusLabel = { active: tr('Actif'), suspended: tr('Suspendu'), stopped: tr('Arrêté'), done: tr('Terminé') } as Record<string, string>

/**
 * Le haut de la fiche projet (A3, 0.8.5, liste validée le 06/12) : la description et l'objectif,
 * repliés à deux lignes, puis le responsable, le statut et la méthode. « Fiche complète » ne les
 * redit plus. À l'ordinateur sur une ligne, libellé et valeur côte à côte, pour se détacher de la
 * fiche en dessous ; au téléphone en lignes libellé et valeur, comme les autres repères. À
 * l'ordinateur, la méthode est déjà dans l'en-tête de la page ; en préparation, le bandeau dit le
 * statut : ni l'une ni l'autre n'y sont redits.
 */
export function ProjectEssentials({ project: p, description, mobile }: { project: ProjectDetail; /** L'éditeur de la description, ou rien pour un lecteur sans description */ description: ReactNode; mobile: boolean }) {
  const facts = ([
    [
      tr('Responsable'),
      <span key="m" className="inline-flex items-center gap-1.5">
        <Initials name={p.manager} size={mobile ? 22 : 20} />
        {p.manager || <span className="font-normal text-muted">{tr('à désigner')}</span>}
      </span>,
    ],
    p.status === 'draft' ? null : [tr('Statut'), statusLabel[p.status] ?? p.status],
    mobile ? [tr('Méthode'), p.simple ? tr('{method} (projet simple)', { method: methodName(p.method) ?? p.method }) : (methodName(p.method) ?? p.method)] : null,
  ] as ([string, ReactNode] | null)[]).filter((f): f is [string, ReactNode] => f !== null)
  return (
    <section aria-label={tr('Repères du projet')} data-essentials className="flex flex-col gap-2">
      {description && (
        <FoldText label={tr('Description et objectif')} className="max-w-3xl">
          {description}
        </FoldText>
      )}
      <dl className={cn('m-0', mobile ? 'flex flex-col gap-2' : 'flex flex-wrap gap-x-8 gap-y-1')}>
        {facts.map(([label, value]) => (
          <div key={label} className={cn('flex min-w-0', mobile ? 'flex-wrap items-center justify-between gap-x-3' : 'items-baseline gap-2')}>
            <dt className={mobile ? 'text-muted' : 'text-[length:var(--sl-text-min)] text-muted'}>{label}</dt>
            <dd className="m-0 font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
