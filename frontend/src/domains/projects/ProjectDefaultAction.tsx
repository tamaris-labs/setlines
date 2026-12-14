import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { IconScale } from '@tabler/icons-react'

import { api, type ArbitrationItem } from '../../api'
import { AnswerDialog } from '../../components/ArbitrationsPanel'
import { QuickCreateHeader } from '../../components/QuickCreateFallback'
import { Button } from '../../components/ui/Button'
import { Fab } from '../../components/ui/Fab'
import { useMobile } from '../../lib/breakpoint'
import { decideLabels, defaultAction } from '../../lib/defaultAction'
import { tr } from '../../lib/i18n'
import { registerPrimary } from '../../lib/pageActions'
import { useMe } from '../../lib/session'

/**
 * Action par défaut de la fiche d'un projet (0.8.3, règle des actions par défaut) : un seul bouton
 * plein, choisi dans cet ordre : « Décider · n » (arbitrages du projet qui attendent la personne,
 * suppléance comprise), « Donner la météo » (projet sans nouvelles, pour qui la donne), « Mettre à
 * jour mes tâches » (contributeur), sinon le « + Nouvelle tâche » de saisie rapide. Les autres
 * verbes restent visibles, en boutons secondaires.
 *
 * Au téléphone, l'en-tête n'existe pas : le bouton flottant porte la décision seule ; la météo et
 * « Mettre à jour mes tâches » gardent leur place dans la synthèse du téléphone, sans doublon.
 * Un projet en préparation ou clos a déjà son bouton plein (« Lancer le projet », « Rouvrir le
 * projet ») : `ownPrimary`, les verbes qui attendent passent en secondaire et le « + » de saisie
 * rapide ne s'ajoute pas (panel de la 0.8.3).
 * Le compte vient de la même requête que le tableau de bord (clé `['me', 'arbitrations']`) : pas
 * d'appel de plus, pas de route nouvelle, les mêmes droits que la liste des arbitrages à rendre.
 */
export function ProjectDefaultAction({
  projectId,
  weather,
  myTasks,
  ownPrimary = false,
}: {
  projectId: string
  /** La fiche porte déjà son bouton plein (projet en préparation à lancer, projet clos à rouvrir) */
  ownPrimary?: boolean
  /** La personne donne la météo ; `quiet` : le projet est sans nouvelles */
  weather?: { onSelect: () => void; quiet: boolean }
  /** Contributeur qui a des tâches à mettre à jour */
  myTasks?: () => void
}) {
  const mobile = useMobile()
  const member = Boolean(useMe().data?.is_member)
  const mine = useQuery({ queryKey: ['me', 'arbitrations'], queryFn: api.arbitrations.mine, enabled: member })
  const [answering, setAnswering] = useState<ArbitrationItem | null>(null)
  // La plus en retard d'abord : la liste du serveur est classée par échéance
  const toDecide = (mine.data ?? []).filter((r) => r.project_id === projectId)
  // En erreur, le compte est inconnu : l'écran garde son action suivante, et le panneau des
  // arbitrages du projet dit l'échec de sa propre liste
  const choice = defaultAction({ decide: mine.isError || !mine.data ? null : toDecide.length, weather: Boolean(weather?.quiet), myTasks: Boolean(myTasks) })
  const decide = choice === 'decide' ? { ...decideLabels(toDecide.length), onSelect: () => setAnswering(toDecide[0]) } : null
  // L'action pleine déclarée retire le « + » de saisie rapide : jamais deux boutons pleins
  const declared = mobile ? Boolean(decide) && !ownPrimary : choice !== null || ownPrimary
  const full = (kind: string) => (!ownPrimary && choice === kind ? 'primary' : 'secondary')
  useEffect(() => (declared ? registerPrimary() : undefined), [declared])
  return (
    <>
      {!mobile && (
        <>
          {decide && (
            <Button size="sm" variant={full('decide')} aria-label={decide.ariaLabel} onClick={decide.onSelect}>
              {decide.label}
            </Button>
          )}
          {weather && (
            <Button size="sm" variant={full('weather')} onClick={weather.onSelect}>
              {tr('Donner la météo')}
            </Button>
          )}
          {myTasks && (
            <Button size="sm" variant={full('myTasks')} onClick={myTasks}>
              {tr('Mettre à jour mes tâches')}
            </Button>
          )}
          {!ownPrimary && <QuickCreateHeader />}
        </>
      )}
      {mobile && decide && !ownPrimary && <Fab action={decide} short={decide.label} icon={<IconScale size={20} aria-hidden="true" />} />}
      {answering && <AnswerDialog r={answering} onClose={() => setAnswering(null)} />}
    </>
  )
}
