import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '../api'
import { toast } from '../components/ui/toast'
import { copyText } from './copyText'
import { tr } from './i18n'

export const favoritesQuery = { queryKey: ['favorites'], queryFn: () => api.favorites.list(), staleTime: 60_000 }

/** Favori d'un écran (vue d'un projet ou écran global) : état et bascule, partout pareil. */
export function useFavorite(projectId: string | null, view: string, label: string) {
  const qc = useQueryClient()
  const favs = useQuery(favoritesQuery)
  const mine = favs.data?.find((f) => f.project_id === projectId && f.view === view && !f.query)
  const toggle = useMutation({
    mutationFn: () => (mine ? api.favorites.remove(mine.id) : api.favorites.add(view, projectId)),
    onSuccess: (list) => {
      qc.setQueryData(['favorites'], list)
      toast.success(mine ? tr('Retiré des favoris : {label}', { label }) : tr('Ajouté aux favoris : {label}', { label }))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  return { on: Boolean(mine), ready: favs.isSuccess, pending: toggle.isPending, toggle: () => toggle.mutate() }
}

/** Copie l'adresse complète d'un écran, en https comme en http (A3) ; message dans les deux cas. */
export function copyLink(hash: string) {
  const url = `${window.location.origin}${window.location.pathname}${hash}`
  void copyText(url).then((done) =>
    done
      ? toast.success(tr('Lien copié'))
      : toast.error(tr('Copie impossible : sélectionnez le lien'), { description: url, duration: 15_000 }),
  )
}
