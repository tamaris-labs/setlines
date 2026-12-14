import { createContext, useContext, useState, type ReactNode } from 'react'

import { api, type Project } from '../../api'
import { askMessage } from '../../components/ui/confirm'
import { RowCheck, SelectionBar } from '../../components/ui/SelectionBar'
import { toast } from '../../components/ui/toast'
import { ToggleButton } from '../../components/ui/ToggleButton'
import { notifyError } from '../../lib/apiError'
import { tr } from '../../lib/i18n'
import { MAX_BATCH, batchSummary, countLabel, toggleKey, useSelection } from '../../lib/selection'

/**
 * Sélection de projets (actions groupées, 0.8.0 ; étude `actions-groupees.md`) : en mode
 * « Sélectionner », la case de chaque ligne prend la place du rang, sans changer la grille de la
 * liste ; la barre propose « Demander un point » et l'export de la sélection.
 */
const Picking = createContext<{ selected: ReadonlySet<string>; toggle: (id: string, range: boolean) => void } | null>(null)

/** Le rang d'un projet, ou sa case en mode « Sélectionner » */
export function RankOrPick({ project, child }: { project: Project; child: boolean }) {
  const pick = useContext(Picking)
  if (!pick) return <>{child ? '' : project.rank}</>
  return <RowCheck className="-my-2" checked={pick.selected.has(project.id)} label={tr('Sélectionner : {name}', { name: project.name })} onToggle={(range) => pick.toggle(project.id, range)} />
}

/** Un projet et ses sous-projets, dans l'ordre de la liste */
const withChildren = (p: Project): Project[] => [p, ...p.children.flatMap(withChildren)]

/**
 * L'état de la sélection de la liste des projets. `scope` (filtre, tri, vue) : la sélection se
 * vide quand la liste change ; `allowed` : le mode n'est offert qu'aux membres, sur la liste.
 */
export function useProjectSelection(sorted: Project[], scope: string, allowed: boolean, onExport: (projects: Project[]) => unknown) {
  const [selecting, setSelecting] = useState(false)
  const [anchor, setAnchor] = useState<string | null>(null)
  const active = selecting && allowed
  const selection = useSelection(`${scope}|${active}`)
  const order = sorted.flatMap(withChildren).filter((p) => !p.masked)
  const picked = order.filter((p) => selection.selected.has(p.id))
  // Maj et clic : l'intervalle ne court que sur les lignes de tête, toujours affichées ; un
  // sous-projet, replié ou non, se coche seul (relecture front de la 0.8.0)
  const heads = sorted.filter((p) => !p.masked).map((p) => p.id)
  const from = anchor !== null && selection.selected.size > 0 ? anchor : null
  const picking = active
    ? {
        selected: selection.selected,
        toggle: (id: string, range: boolean) => {
          const next = toggleKey(selection.selected, id, heads, from, range)
          setAnchor(id)
          if (next.size > MAX_BATCH) toast.error(tr('{n} projets au plus par action groupée', { n: MAX_BATCH }))
          else selection.onChange(next)
        },
      }
    : null

  const askPoint = async () => {
    const names = picked.slice(0, 4).map((p) => p.name).join(', ') + (picked.length > 4 ? tr(' et {n} autres', { n: picked.length - 4 }) : '')
    const body = await askMessage(
      tr('Demander un point sur {what}', { what: countLabel(picked.length, tr('projet'), tr('projets')) }),
      tr('{names}. Le message entre au fil de chaque projet ; ses responsables sont prévenus.', { names }),
      tr('Demander le point'),
      { label: tr('Message'), placeholder: tr('Par exemple : où en est-on avant le comité ?') },
    )
    if (!body) return
    try {
      const out = await api.project.batch(picked.map((p) => p.id), body)
      const text = batchSummary(out, (n) => {
        const what = countLabel(n, tr('projet'), tr('projets'))
        return out.told > 1 ? tr('Point demandé sur {what}, {told} personnes prévenues', { what, told: out.told }) : tr('Point demandé sur {what}, {told} personne prévenue', { what, told: out.told })
      })
      if (out.refused.length) toast.error(text, { duration: Infinity })
      else toast.success(text)
      selection.clear()
    } catch (e) {
      notifyError(e)
    }
  }

  const writable = picked.some((p) => p.access?.can_comment)
  const selectToggle = allowed && (
    <ToggleButton pressed={active} onPressedChange={setSelecting} disabled={!sorted.length}>
      {tr('Sélectionner')}
    </ToggleButton>
  )
  const provide = (rows: ReactNode) => <Picking.Provider value={picking}>{rows}</Picking.Provider>
  const bar = active && (
    <div className="px-4 lg:px-5">
      <SelectionBar
        count={picked.length}
        label={countLabel(picked.length, tr('projet sélectionné'), tr('projets sélectionnés'))}
        cleared={selection.cleared}
        onClear={selection.clear}
        actions={[
          {
            label: tr('Demander un point'),
            onSelect: () => void askPoint(),
            disabled: !writable,
            title: writable ? undefined : tr('Vos droits ne permettent d’écrire dans les échanges d’aucun de ces projets'),
          },
          { label: tr('Exporter la sélection (CSV)'), group: 'export', onSelect: () => void onExport(picked.map((p) => ({ ...p, children: [] }))) },
        ]}
      />
    </div>
  )
  return { selectToggle, provide, bar }
}
