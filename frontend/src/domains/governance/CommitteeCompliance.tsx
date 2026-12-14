import type { CommitteeLine, CommitteeOut } from '../../api'
import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'

// Une phrase par porte : « le lancement », « la clôture » (l'article suit le genre, vérification 0.7.4)
const BLOCKS: Record<string, string> = { launch: tr('bloque le lancement'), closeout: tr('bloque la clôture') }

/** « Conformité : 3 projets en manque, dont 1 bloqué » (0.5.3, vue 8) : la diapositive d'ouverture. */
export function complianceSummary(c: CommitteeOut): string | null {
  const s = c.compliance
  if (!s || s.missing === 0) return null
  const head = s.missing === 1 ? tr('Conformité : 1 projet en manque') : tr('Conformité : {n} projets en manque', { n: s.missing })
  if (!s.blocked) return head
  return `${head}${s.blocked === 1 ? tr(', dont 1 bloqué') : tr(', dont {n} bloqués', { n: s.blocked })}`
}

/**
 * Points obligatoires manquants d'un projet du dossier (0.5.3, vue 8), résumés en 0.5.4 (retour
 * du 29/11 au téléphone) : une ligne par check-list (« AIPD : 4 points à faire · Homologation : 5 »),
 * le détail replié, et chaque point qui bloque le passage en clair. Jamais les teintes de la
 * météo : un manque est neutre et marqué ▲, un blocage en rouge d'alerte et marqué ■.
 */
export function CompliancePoints({ line, large }: { line: CommitteeLine; large?: boolean }) {
  const points = line.compliance ?? []
  if (!points.length) return null
  const counts = new Map<string, number>()
  for (const p of points) counts.set(p.template, (counts.get(p.template) ?? 0) + 1)
  const summary = [...counts].map(([template, n], i) =>
    i ? tr('{template} : {n}', { template, n }) : n === 1 ? tr('{template} : 1 point à faire', { template }) : tr('{template} : {n} points à faire', { template, n }),
  )
  const blocking = points.filter((p) => p.blocking)
  const rest = points.filter((p) => !p.blocking)
  const head = (
    <>
      <span aria-hidden="true">▲ </span>
      {summary.join(' · ')}
    </>
  )
  return (
    <div className={cn('flex flex-col', large ? 'gap-1.5' : 'mt-1 gap-0.5 text-[length:var(--sl-text-small)]')}>
      {blocking.map((p, i) => (
        <p key={i} className="m-0 flex flex-wrap items-baseline gap-x-2">
          <span>
            {p.template} : {p.label}
          </span>
          <span className="font-semibold text-danger">
            <span aria-hidden="true">■ </span>
            {BLOCKS[p.gate ?? 'launch']}
          </span>
        </p>
      ))}
      {rest.length ? (
        <details className="text-muted">
          <summary className="cursor-pointer">{head}</summary>
          <ul className={cn('m-0 flex list-none flex-col p-0 pl-4 text-ink', large ? 'mt-1.5 gap-1.5' : 'mt-0.5 gap-0.5')}>
            {rest.map((p, i) => (
              <li key={i}>
                {p.template} : {p.label}
              </li>
            ))}
          </ul>
        </details>
      ) : (
        <p className="m-0 text-muted">{head}</p>
      )}
    </div>
  )
}
