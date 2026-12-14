import { useQuery } from '@tanstack/react-query'

import { api, type ProjectDetail, type Weather } from '../../api'
import { printableHtml } from '../../lib/assistant'
import { cn } from '../../lib/cn'
import { localToday } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { download } from '../../lib/download'
import { fileName, stem } from '../../lib/exports'
import { useMe } from '../../lib/session'
import { Menu, MenuContent, MenuItem, MenuTrigger } from '../../components/ui/Menu'
import { projectSheet } from '../../lib/projectSheet'
import { toast } from '../../components/ui/toast'

/**
 * « Fiche d'une page (PDF) » (0.1.17, E19) : la fiche du projet mise en page pour l'impression,
 * à diffuser (aux élus, à la direction, au client). Le navigateur l'imprime ou l'enregistre en PDF.
 */
export function ProjectSheetButton({
  project: p,
  progress,
  weather,
  planned,
  committed,
  spent,
  className,
}: {
  project: ProjectDetail
  progress: number
  weather: Weather
  planned?: number | null
  committed?: number | null
  spent?: number | null
  className?: string
}) {
  const active = !p.children.length && p.status === 'active'
  const projection = useQuery({ queryKey: ['projection', p.id], queryFn: () => api.projection(p.id), enabled: active })
  if (p.access.vendor_view) return null
  const open = () => {
    const text = projectSheet(p, {
      today: localToday(),
      progress,
      weather,
      forecastEnd: projection.data?.forecast_end,
      slipDays: projection.data?.slip_days ?? 0,
      planned,
      committed,
      spent,
    })
    const w = window.open('', '_blank', 'noopener=no')
    if (!w) {
      toast.error(tr('Fenêtre d’impression bloquée par le navigateur'))
      return
    }
    w.document.write(printableHtml(p.name, text))
    w.document.close()
    w.focus()
    w.print()
  }
  return (
    <button type="button" className={cn('bg-transparent p-0 text-accent hover:underline', className)} onClick={open}>
      {tr('Fiche d’une page (PDF)')}
    </button>
  )
}

/**
 * « Dossier projet (PDF) » (0.2.2, demande du 17/11 ; fait par le serveur en 0.3.0) : fiche,
 * jalons, météos, planning, budget, risques, décisions, documents et journal, avec les droits de
 * la personne (une partie qu'elle ne lit pas est absente). Pour un programme : le dossier
 * consolidé, seul ou avec celui de chacun des projets qu'elle lit. Invités et prestataires
 * n'exportent pas.
 */
export function ProjectDossierButton({ project: p, className }: { project: ProjectDetail; className?: string }) {
  const me = useMe().data
  if (p.access.vendor_view || !me?.is_member) return null
  const save = async (children: boolean) => {
    const wait = toast.loading(tr('Préparation du dossier…'))
    try {
      download(await api.project.dossier(p.id, children), `${fileName(stem('dossier'), p.name, localToday())}.pdf`)
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      toast.dismiss(wait)
    }
  }
  const link = cn('bg-transparent p-0 text-accent hover:underline', className)
  if (!p.children.length) {
    return (
      <button type="button" className={link} onClick={() => void save(false)}>
        {tr('Dossier projet (PDF)')}
      </button>
    )
  }
  return (
    <Menu>
      <MenuTrigger asChild>
        <button type="button" className={link}>
          {tr('Dossier du programme (PDF)')}
        </button>
      </MenuTrigger>
      <MenuContent>
        <MenuItem onSelect={() => void save(false)}>{tr('Le programme seul')}</MenuItem>
        <MenuItem onSelect={() => void save(true)}>{tr('Avec le dossier de chacun de ses projets')}</MenuItem>
      </MenuContent>
    </Menu>
  )
}
