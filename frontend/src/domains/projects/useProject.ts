import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'

import { api, ApiError, isStale, type ProjectDetail, type ProjectPatch, type Weather } from '../../api'
import { notifyWithUndo, toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'
import { forgetProject } from '../../lib/places'
import { weatherSend } from '../../lib/weather'

/**
 * Données et actions d'une fiche projet. Chaque modification s'affiche tout de suite
 * (mise à jour optimiste), puis propose « Annuler », qui renvoie l'état précédent.
 */
const STALE_TOAST = 'project-stale'

export function useProject(id: string) {
  const qc = useQueryClient()
  const key = ['project', id]
  const query = useQuery({ queryKey: key, queryFn: () => api.project.get(id) })
  // Projet devenu introuvable pour la personne : il quitte ses récents (nom compris)
  const gone = query.error instanceof ApiError && query.error.status === 404
  useEffect(() => {
    if (gone) forgetProject(id)
  }, [gone, id])
  const activity = useQuery({ queryKey: [...key, 'activity'], queryFn: () => api.project.activity(id) })

  const refresh = () => {
    qc.invalidateQueries({ queryKey: [...key, 'activity'] })
    qc.invalidateQueries({ queryKey: ['projects'] })
    qc.invalidateQueries({ queryKey: ['summary'] })
    // Risque survenu : une action « Problème » ; lien jalon ou tâche : compteur du planning
    qc.invalidateQueries({ queryKey: ['actions', id] })
    qc.invalidateQueries({ queryKey: ['plan', id] })
    // Écart au-delà du seuil : une demande d'accord au commanditaire a pu s'ouvrir (0.1.2)
    qc.invalidateQueries({ queryKey: ['arbitrations', id] })
  }
  const reload = () => {
    qc.invalidateQueries({ queryKey: key })
    refresh()
  }
  const fail = (error: Error) => {
    toast.error(error.message)
    reload()
  }

  // Les enregistrements partent l'un après l'autre : chacun envoie la version rendue par le précédent (B-17)
  const queue = useRef<Promise<unknown>>(Promise.resolve())
  const patch = useMutation({
    mutationFn: (body: ProjectPatch) => {
      const job = queue.current.then(async () => {
        const data = await api.project.patch(id, body, qc.getQueryData<ProjectDetail>(key)?.version)
        qc.setQueryData(key, data)
        return data
      })
      queue.current = job.catch(() => undefined)
      return job
    },
    onMutate: async (body) => {
      await qc.cancelQueries({ queryKey: key, exact: true })
      const previous = qc.getQueryData<ProjectDetail>(key)
      if (previous) qc.setQueryData(key, { ...previous, ...body })
      return { previous }
    },
    onError: async (error: Error, body, context) => {
      if (context?.previous) qc.setQueryData(key, context.previous)
      if (!isStale(error)) return void toast.error(error.message)
      // Quelqu'un a modifié la fiche entre-temps (409, B-17) : l'écran repart de l'état du serveur,
      // et la saisie n'est pas perdue : « Réappliquer » la renvoie sur cet état
      await qc.refetchQueries({ queryKey: key, exact: true })
      toast.error(error.message, {
        id: STALE_TOAST,
        duration: 15000,
        action: { label: tr('Réappliquer'), onClick: () => patch.mutate(body) },
      })
    },
    onSuccess: (data) => qc.setQueryData(key, data),
    onSettled: refresh,
  })

  const save = (body: ProjectPatch, label: string) => {
    const current = query.data
    if (!current) return
    const before = Object.fromEntries(
      Object.keys(body).map((k) => [k, (current as unknown as Record<string, unknown>)[k]]),
    ) as ProjectPatch
    // Annuler un écart à la référence (rc.27, option C) garde son motif : le serveur le demande aussi
    if (body.reason) before.reason = body.reason
    patch.mutate(body, { onSuccess: () => notifyWithUndo(label, () => patch.mutate(before)) })
  }

  const weather = useMutation({
    mutationFn: ({ value, comment }: { value: Weather; comment?: string }) =>
      api.project.weather(id, value, comment),
    onSuccess: (data) => {
      qc.setQueryData(key, data)
      refresh()
    },
    onError: fail,
  })

  // Dit s'il a réussi (l'échec est notifié) : la feuille du téléphone l'attend (0.7.2)
  const setWeather = async (value: Weather, comment?: string): Promise<boolean> => {
    const previous = query.data?.weather
    // « Donner des nouvelles » en « Calme » sur un projet calme ne faisait rien (retour du 15/11)
    const send = weatherSend(previous, value, comment)
    if (send === 'nothing' || !previous) return true
    try {
      await weather.mutateAsync(send === 'confirm' ? { value } : { value, comment })
    } catch {
      return false
    }
    if (send === 'news') toast(tr('Nouvelles envoyées'))
    else if (send === 'confirm') toast(tr('Météo confirmée'))
    else
      notifyWithUndo(tr('Météo mise à jour'), () =>
        weather.mutate({ value: previous, comment: tr('Annulation du changement de météo') }),
      )
    return true
  }

  const rank = useMutation({
    mutationFn: (value: number) => api.project.rank(id, value),
    onSuccess: (data) => {
      qc.setQueryData(key, data)
      refresh()
    },
    onError: fail,
  })

  const setRank = (value: number) => {
    const previous = query.data?.rank
    if (!previous || previous === value) return
    rank.mutate(value, {
      onSuccess: (data) => notifyWithUndo(tr('Rang : {previous} → {rank}', { previous, rank: data.rank }), () => rank.mutate(previous)),
    })
  }

  /** Action sur un jalon ou un risque, suivie d'un rechargement de la fiche. */
  // Dit s'il a réussi (l'échec est notifié) : une fenêtre l'attend avant de se fermer (0.7.2)
  const run = async (action: () => Promise<unknown>, label?: string, undo?: () => Promise<unknown>): Promise<boolean> => {
    try {
      await action()
      reload()
      if (label && undo)
        notifyWithUndo(label, async () => {
          await undo()
          reload()
        })
      else if (label) toast(label)
      return true
    } catch (error) {
      fail(error as Error)
      return false
    }
  }

  /**
   * Enregistrement d'une fenêtre de saisie (coque, 0.7.1) : l'erreur remonte à la coque, qui reste
   * ouverte et la range sous son champ ; le succès recharge la fiche et s'annonce.
   */
  const submit = async (action: () => Promise<unknown>, label: string) => {
    await action()
    reload()
    toast.success(label)
  }

  return { query, activity, save, setWeather, setRank, run, submit }
}
