import { useQuery, useQueryClient } from '@tanstack/react-query'
import { askConfirm, askGap } from '../components/ui/confirm'
import { useCallback, useEffect, useRef, useState } from 'react'

import { api, isStale, type NewPlanItem, type Plan, type PlanChanges } from '../api'
import { notifyWithUndo, toast } from '../components/ui/toast'
import { storePlan } from '../lib/planCache'
import { dependencyIndex, diffPlans, isEmpty, originOf, toGantt } from './adapter'
import { mergePlan } from './mergePlan'
import { history, type History, type Task } from './schedule'
import { buildCalendar, setWorkCalendar } from './workCalendar'
import { tr } from '../lib/i18n'
import { isDeclined, withReason } from '../lib/reason'

/**
 * Planning d'un projet, avec annulation persistée : chaque état affiché est enregistré côté
 * serveur. Annuler, c'est renvoyer au serveur l'écart vers l'état précédent.
 *
 * Les envois sont mis en file : deux manipulations rapides partent dans l'ordre.
 */
const UNDO_TOAST = 'plan-undo'

/** Chaque tâche modifiée part avec la version que l'écran a reçue (B-17) : 409 si quelqu'un l'a changée */
/** Empreinte d'un planning : tâches et leur version, liens. Deux relectures identiques ont la même. */
function planSignature(plan: Plan): string {
  const tasks = plan.tasks.map((t) => `${t.id}:${t.version ?? ''}`).sort()
  const links = plan.dependencies.map((d) => d.id).sort()
  return `${tasks.join(',')}|${links.join(',')}`
}

function withVersions(changes: PlanChanges, plan: Plan | null): PlanChanges {
  const versions = new Map((plan?.tasks ?? []).map((t) => [t.id, t.version]))
  return { ...changes, updates: changes.updates.map((u) => ({ ...u, version: versions.get(u.id) })) }
}

export function usePlan(projectId: string) {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['plan', projectId], queryFn: () => api.plan.get(projectId) })
  const [origin, setOrigin] = useState<number | null>(null)
  const [h, setH] = useState<History<Task[]> | null>(null)
  const server = useRef<Plan | null>(null)
  const queue = useRef<Promise<unknown>>(Promise.resolve())
  const [saving, setSaving] = useState(false)
  // Motif donné au dernier enregistrement : annuler ou rétablir ce déplacement le garde (rc.27)
  const lastReason = useRef<string | undefined>(undefined)

  // Premier chargement : l'origine du calendrier est fixée pour la durée de la page.
  // Relecture du serveur ensuite (restauration depuis la notification ou la corbeille, #484) :
  // si le planning a changé ailleurs, l'écran en repart et l'historique local aussi, car annuler
  // vers l'état d'avant n'a plus de sens. Une relecture identique garde l'historique ; une
  // relecture arrivée pendant un envoi est laissée, la réponse de l'envoi fait foi.
  const pending = useRef(0)
  useEffect(() => {
    const data = query.data
    if (!data) return
    if (!h) {
      const o = originOf(data)
      server.current = data
      setOrigin(o)
      setH(history.init(toGantt(data, o)))
      return
    }
    if (data === server.current || origin === null || pending.current > 0) return
    if (server.current && planSignature(data) === planSignature(server.current)) {
      server.current = data
      return
    }
    const o = Math.min(origin, originOf(data))
    server.current = data
    if (o !== origin) setOrigin(o)
    toast.dismiss(UNDO_TOAST)
    setH(history.init(toGantt(data, o)))
  }, [query.data, h, origin])

  // Calendrier ouvré de l'organisation (P15) : les durées du Gantt se comptent en jours ouvrés
  // comme au serveur, qui recale tout de même à l'enregistrement
  const workDays = useQuery({ queryKey: ['work-calendar'], queryFn: api.workCalendar.get, staleTime: 5 * 60_000 })
  useEffect(() => {
    if (origin === null || !workDays.data) return
    setWorkCalendar(buildCalendar(origin, [...workDays.data.holidays, ...workDays.data.days_off]))
    return () => setWorkCalendar(null)
  }, [origin, workDays.data])

  useEffect(() => () => void toast.dismiss(UNDO_TOAST), [])

  const refreshOthers = useCallback(() => {
    qc.invalidateQueries({ queryKey: ['project', projectId] })
    qc.invalidateQueries({ queryKey: ['projects'] })
    qc.invalidateQueries({ queryKey: ['summary'] })
  }, [qc, projectId])

  const received = useCallback(
    (plan: Plan, o: number) => {
      server.current = plan
      void storePlan(qc, projectId, plan)
      refreshOthers()
      return toGantt(plan, o)
    },
    [qc, projectId, refreshOthers],
  )

  /**
   * Enregistre un lot. Si le projet est lancé et que le recalcul déplace son début, sa fin ou un jalon
   * de sa référence, le serveur refuse sans rien écrire : le motif est demandé une fois, puis le même
   * lot est renvoyé avec lui (rc.27, option C). Renoncer annule le geste.
   */
  const applyPlan = useCallback(
    (changes: PlanChanges, known?: string) =>
      withReason(
        (reason) => {
          if (reason) lastReason.current = reason
          // Réponse partielle (0.1.16) reportée sur le planning reçu : les envois sont en file,
          // `server.current` est donc la réponse du précédent
          const sent = withVersions(reason ? { ...changes, reason } : changes, server.current)
          return api.plan.apply(projectId, sent, true).then((plan) => mergePlan(server.current, plan))
        },
        askGap,
        known,
      ),
    [projectId],
  )

  // `reload` est redéfinie à chaque rendu : l'envoi en file appelle toujours la dernière (A3.1)
  const reloadRef = useRef<(changes: PlanChanges, message: string) => Promise<void>>(async () => {})

  /** Envoie au serveur le passage de `from` à `to` ; renvoie l'état retenu par le serveur. */
  const send = useCallback(
    (from: Task[], to: Task[], label: string, known?: string) => {
      if (origin === null || !server.current) return Promise.resolve(to)
      const changes = diffPlans(origin, from, to, dependencyIndex(server.current), label)
      if (isEmpty(changes)) return Promise.resolve(to)
      pending.current += 1
      const job = queue.current.then(async () => {
        setSaving(true)
        try {
          // Versions lues au moment de l'envoi : un envoi en file suit la réponse du précédent
          return received(await applyPlan(changes, known), origin)
        } catch (error) {
          if (isStale(error)) await reloadRef.current(changes, error.message)
          throw error
        } finally {
          setSaving(false)
          pending.current -= 1
        }
      })
      queue.current = job.catch(() => undefined)
      return job
    },
    [origin, received, applyPlan],
  )

  const current = useRef(h)
  current.current = h

  /**
   * Quelqu'un a modifié le planning entre-temps (409, B-17) : l'écran repart de l'état du serveur,
   * et la modification de la personne n'est pas perdue : « Réappliquer » la renvoie sur cet état.
   */
  async function reload(changes: PlanChanges, message: string) {
    if (origin === null) return
    const fresh = await api.plan.get(projectId)
    setH(history.init(received(fresh, origin)))
    toast.error(message, {
      id: UNDO_TOAST,
      duration: 15000,
      action: { label: tr('Réappliquer'), onClick: () => void structural(() => applyPlan(changes), tr('Modification réappliquée')) },
    })
  }
  reloadRef.current = reload

  const commit = (next: Task[], label: string) => {
    const cur = current.current
    if (!cur) return
    const before = cur.present
    const pushed = history.push(cur, next)
    current.current = pushed
    setH(pushed)
    lastReason.current = undefined
    send(before, next, label)
      .then((confirmed) => {
        setH((cur) => (cur ? { ...cur, present: confirmed } : cur))
        // Une seule offre d'annulation à la fois, retirée dès qu'on annule ou quitte la page
        notifyWithUndo(label, undo, UNDO_TOAST)
      })
      .catch((error: Error) => {
        if (isStale(error)) return // déjà rechargé, la saisie est offerte à nouveau
        setH((cur) => (cur ? history.undo(cur) : cur))
        if (!isDeclined(error)) toast.error(error.message) // sans motif, le geste est annulé sans bruit
      })
  }

  // Les envois au serveur restent hors des fonctions de mise à jour d'état :
  // React peut appeler celles-ci deux fois en mode strict.
  const travel = (direction: 'undo' | 'redo') => {
    const cur = current.current
    if (!cur) return
    const target = direction === 'undo' ? cur.past[cur.past.length - 1] : cur.future[0]
    if (!target) return
    toast.dismiss(UNDO_TOAST)
    const moved = direction === 'undo' ? history.undo(cur) : history.redo(cur)
    current.current = moved
    setH(moved)
    send(cur.present, target, direction === 'undo' ? tr('Annulation') : tr('Rétablissement'), lastReason.current)
      .then((confirmed) => setH((now) => (now ? { ...now, present: confirmed } : now)))
      .catch((error: Error) => {
        if (isDeclined(error)) {
          // Sans motif, l'annulation n'a pas lieu : l'écran revient à l'état enregistré
          current.current = cur
          setH(cur)
        } else if (!isStale(error)) toast.error(error.message)
      })
  }
  function undo() {
    travel('undo')
  }
  const redo = () => travel('redo')

  /** Ajout ou suppression : l'historique repart de l'état serveur (non annulable). */
  const structural = async (action: () => Promise<Plan>, message: string, newOrigin = false): Promise<Plan | undefined> => {
    if (origin === null) return undefined
    pending.current += 1
    try {
      const plan = (await (queue.current = queue.current.then(action))) as Plan
      // Un planning généré peut commencer avant l'origine du calendrier : on la recale
      const o = newOrigin ? Math.min(origin, originOf(plan)) : origin
      if (o !== origin) setOrigin(o)
      setH(history.init(received(plan, o)))
      if (message) toast(message)
      return plan
    } catch (error) {
      if (isDeclined(error)) return undefined
      if (isStale(error)) setH(history.init(received(await api.plan.get(projectId), origin)))
      toast.error((error as Error).message)
      return undefined
    } finally {
      pending.current -= 1
    }
  }

  const add = (item: NewPlanItem, message: string) => structural(() => api.plan.add(projectId, item), message)
  const remove = async (task: Task) => {
    // Une phase emporte ses tâches : on confirme ; le reste s'annule par la notification
    const children = (current.current?.present ?? []).filter((t) => t.phaseId === task.id).length
    if (children && !(await askConfirm(tr('Supprimer « {name} » ?', { name: task.name }), tr('La phase et ses {children} tâche{v} seront supprimées.', { children, v: children > 1 ? 's' : '' })))) return
    return structural(() => api.plan.remove(task.id), '')
  }

  /** Ranger une ligne (lot CF) : avant une autre, ou dans un lot ; l'historique repart du serveur. */
  const reorder = (task: Task, phaseId: string | null, beforeId: string | null) =>
    structural(() => api.plan.move(task.id, phaseId, beforeId, server.current?.tasks.find((t) => t.id === task.id)?.version), '')

  const applyTemplate = (templateId: string, name: string) =>
    structural(() => api.create.applyTemplate(projectId, templateId), tr('Modèle « {name} » appliqué : ajustez le planning', { name }), true)

  return { query, origin, h, saving, commit, undo, redo, add, remove, reorder, applyTemplate, plan: server.current }
}
