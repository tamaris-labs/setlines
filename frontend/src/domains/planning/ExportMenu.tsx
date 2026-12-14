import { localToday } from '../../lib/format'
import { useState } from 'react'

import { api, type Plan } from '../../api'
import { download, printPalette, pngToPdf, svgToPng } from '../../lib/download'
import { fileName, ganttSvg, stem } from '../../lib/exports'
import { useMe } from '../../lib/session'
import { Button } from '../../components/ui/Button'
import { Menu, MenuContent, MenuItem, MenuTrigger } from '../../components/ui/Menu'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

type Format = 'pdf' | 'png' | 'xlsx' | 'xml'

const READY: Record<Format, string> = { pdf: tr('PDF prêt'), png: tr('Image prête'), xlsx: tr('Classeur Excel prêt'), xml: tr('Fichier MS Project prêt') }

/**
 * Exporter le planning : une page (image PNG ou PDF A4 paysage), ou un classeur Excel d'une ligne
 * par élément, ou un fichier MS Project (XML, 0.4.0), produits par le serveur avec les droits de la
 * personne. Membres seulement.
 */
export function ExportPlanMenu({ plan }: { plan: Plan }) {
  const me = useMe().data
  const [busy, setBusy] = useState(false)
  if (!me?.is_member) return null

  const run = async (format: Format) => {
    setBusy(true)
    const today = localToday()
    const name = fileName(stem('planning'), plan.project_name, today)
    try {
      if (format === 'xlsx') {
        // Le serveur produit le classeur et trace l'export
        download(await api.plan.xlsx(plan.project_id), `${name}.xlsx`)
      } else if (format === 'xml') {
        // MS Project (0.4.0) : liens typés, dates réelles et calendrier, sans montants
        download(await api.plan.xml(plan.project_id), `${name}.xml`)
      } else {
        // Le serveur autorise et trace l'export avant que le fichier soit produit
        await api.recordExport(format === 'pdf' ? 'gantt-pdf' : 'gantt-png', plan.project_id)
        const page = ganttSvg(plan, { today, palette: printPalette() })
        const png = await svgToPng(page.svg, page.width, page.height)
        if (format === 'png') download(png, `${name}.png`)
        else download(await pngToPdf(png, tr('Planning · {project_name}', { project_name: plan.project_name })), `${name}.pdf`)
      }
      toast.success(READY[format])
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Menu>
      <MenuTrigger asChild>
        <Button size="sm" variant="ghost" disabled={busy}>
          {busy ? tr('Export…') : tr('Exporter')}
        </Button>
      </MenuTrigger>
      <MenuContent>
        <MenuItem onSelect={() => void run('pdf')}>{tr('PDF (une page A4)')}</MenuItem>
        <MenuItem onSelect={() => void run('png')}>{tr('Image (PNG)')}</MenuItem>
        <MenuItem onSelect={() => void run('xlsx')}>{tr('Excel (une ligne par élément)')}</MenuItem>
        <MenuItem onSelect={() => void run('xml')}>{tr('MS Project (XML)')}</MenuItem>
      </MenuContent>
    </Menu>
  )
}
