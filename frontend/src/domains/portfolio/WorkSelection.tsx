import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

import { api, type BatchOut, type TaskBatch, type WorkItem } from '../../api'
import { RowCheck, SelectionBar } from '../../components/ui/SelectionBar'
import { notifyWithUndo, toast } from '../../components/ui/toast'
import { ToggleButton } from '../../components/ui/ToggleButton'
import { notifyError } from '../../lib/apiError'
import { tr } from '../../lib/i18n'
import { MAX_BATCH, batchSummary, countLabel, toggleKey, useSelection } from '../../lib/selection'

/** Une ligne qui se coche en mode « Sélectionner » : une tâche du planning qu'on peut faire avancer. */
export const pickable = (i: WorkItem) => i.kind === 'task' && i.can_update

/**
 * Actions groupées sur « Mon travail » (0.8.0, étude `actions-groupees.md`) : en mode
 * « Sélectionner », les tâches du planning se cochent ; la barre propose 100 %, décaler d'une
 * semaine, 0 % et la corbeille, chaque tâche avec ses droits, et « Annuler » défait le lot. La
 * sélection se vide quand la liste change (étiquette).
 */
export function useWorkSelection(shown: WorkItem[], labelFilter: string) {
  const qc = useQueryClient()
  const [selecting, setSelecting] = useState(false)
  const selection = useSelection(`${labelFilter}|${selecting}`)
  // Les tâches qu'on peut faire avancer ; « À suivre » (lecture) n'a pas de case
  const tasks = shown.filter(pickable)
  const picked = tasks.filter((i) => selection.selected.has(i.id))
  // Plus aucune tâche à cocher (corbeille, filtre) : le mode s'éteint avec son bouton
  useEffect(() => {
    if (!tasks.length) setSelecting(false)
  }, [tasks.length])
  // Retour du téléphone (0.8.5, A2) : en mode « Sélectionner », rien de cochable ne reste replié.
  // Les plis « Plus tard » et « Sans échéance » qui ont une tâche cochable s'ouvrent, la première
  // case vient à l'écran ; à la sortie, chaque pli revient tel qu'il était.
  useEffect(() => {
    const card = document.getElementById('carte-my_work')
    if (!card) return
    const folds = [...card.querySelectorAll<HTMLDetailsElement>('details[data-pick-fold]')]
    if (selecting) {
      for (const d of folds) {
        d.dataset.wasOpen = d.open ? '1' : ''
        d.open = true
      }
      card.querySelector<HTMLElement>('[data-pick-row] input[type="checkbox"]')?.scrollIntoView({ block: 'nearest' })
    } else {
      for (const d of folds) {
        if (d.dataset.wasOpen === undefined) continue
        d.open = d.dataset.wasOpen === '1'
        delete d.dataset.wasOpen
      }
    }
  }, [selecting])
  // Une case à la fois : les groupes et les plis de la liste ne suivent pas l'ordre des données,
  // un intervalle par Maj et clic pourrait viser des tâches repliées (relecture front de la 0.8.0)
  const pick = (i: WorkItem) => {
    const next = toggleKey(selection.selected, i.id, [], null, false)
    if (next.size > MAX_BATCH) toast.error(tr('{n} tâches au plus par action groupée', { n: MAX_BATCH }))
    else selection.onChange(next)
  }
  // En mode « Sélectionner », une tâche cochable a sa case (toucher la ligne la coche aussi, A2) ; la case « Marquer faite » d'une action
  // s'efface, pour qu'aucune case n'agisse aussitôt (panel « après »), et laisse une cale à sa place.
  // Retour du téléphone (0.8.5, A2) : les autres lignes ne reçoivent plus de cale au téléphone,
  // elles ne se décalent plus ; à l'ordinateur, la cale garde la place de leur case.
  const pickBox = (i: WorkItem) =>
    pickable(i) ? (
      <RowCheck className="w-12 max-lg:self-stretch lg:-mx-3.5" checked={selection.selected.has(i.id)} label={tr('Sélectionner : {title}', { title: i.title })} onToggle={() => pick(i)} />
    ) : i.kind === 'action' ? (
      <span aria-hidden="true" className="w-12 shrink-0 lg:w-5" />
    ) : (
      <span aria-hidden="true" className="hidden shrink-0 lg:block lg:w-5" />
    )
  const refreshAll = () => {
    qc.invalidateQueries({ queryKey: ['me', 'work'] })
    qc.invalidateQueries({ queryKey: ['plan'] })
    qc.invalidateQueries({ queryKey: ['project'] })
  }
  /** Une action sur les tâches cochées ; « Annuler » rejoue les valeurs d'avant, avec les mêmes droits */
  const runBatch = async (body: TaskBatch, done: (n: number) => string) => {
    let out: BatchOut
    try {
      out = await api.plan.batch(body)
    } catch (e) {
      notifyError(e)
      return
    }
    refreshAll()
    selection.clear()
    const text = batchSummary(out, done)
    if (!out.done.length) return void toast.error(text, { duration: Infinity })
    const undo = async () => {
      const trash = out.done.map((id) => out.before[id]?.trash_id).filter((t): t is string => Boolean(t))
      if (!trash.length) return void (await api.plan.batch({ ids: out.done, action: 'restore', values: out.before }))
      // Chaque élément de la corbeille revient seul : un échec n'arrête pas les autres
      const back = await Promise.allSettled(trash.map((t) => api.trash.restore(t)))
      const failed = back.find((r): r is PromiseRejectedResult => r.status === 'rejected')
      if (failed) throw failed.reason
    }
    notifyWithUndo(text, () => void undo().then(refreshAll, notifyError))
  }
  const taskCount = (n: number, one: string, many: string) => countLabel(n, one, many)
  const batchActions = [
    {
      label: tr('Passer à 100 %'),
      onSelect: () => void runBatch({ ids: picked.map((i) => i.id), action: 'progress', progress: 100 }, (n) => taskCount(n, tr('tâche à 100 %'), tr('tâches à 100 %'))),
    },
    {
      label: tr('Décaler d’une semaine'),
      // Vérification des profils de la 0.8.0 (1.0.0) : un contributeur avance ses tâches, il ne
      // les décale pas ; le bouton le dit au lieu d'un refus tâche par tâche
      disabled: picked.some((i) => !i.can_plan),
      title: picked.some((i) => !i.can_plan) ? tr('Décaler demande de pouvoir modifier le planning du projet') : undefined,
      onSelect: () => void runBatch({ ids: picked.map((i) => i.id), action: 'shift', days: 7 }, (n) => taskCount(n, tr('tâche décalée d’une semaine'), tr('tâches décalées d’une semaine'))),
    },
    {
      label: tr('Remettre à 0 %'),
      onSelect: () => void runBatch({ ids: picked.map((i) => i.id), action: 'progress', progress: 0 }, (n) => taskCount(n, tr('tâche remise à 0 %'), tr('tâches remises à 0 %'))),
    },
    {
      label: tr('Mettre à la corbeille'),
      danger: true,
      onSelect: () => void runBatch({ ids: picked.map((i) => i.id), action: 'trash' }, (n) => taskCount(n, tr('tâche mise à la corbeille'), tr('tâches mises à la corbeille'))),
    },
  ]
  const selectToggle = tasks.length > 0 && (
    <ToggleButton pressed={selecting} onPressedChange={setSelecting}>
      {tr('Sélectionner')}
    </ToggleButton>
  )
  const bar = selecting && (
    <div className="px-5">
      <SelectionBar
        count={picked.length}
        label={countLabel(picked.length, tr('tâche sélectionnée'), tr('tâches sélectionnées'))}
        cleared={selection.cleared}
        onClear={selection.clear}
        actions={batchActions}
      />
    </div>
  )
  return { selecting, selectToggle, pickBox, pick, bar }
}
