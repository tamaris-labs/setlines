import { useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'

import { api, lastApiActivity } from '../api'
import { tr } from '../lib/i18n'
import { minutesLeftToWarn } from '../lib/idle'
import { useMe } from '../lib/session'
import { toast } from './ui/toast'

const ID = 'session-idle'
const CHECK_MS = 30_000

/**
 * RGAA 13.1 (0.9.2) : avant la fermeture de la session pour inactivité, une notification annoncée
 * le dit et propose « Rester connecté » ; une seule requête au serveur repousse la fin.
 */
export function SessionTimeout() {
  const me = useMe().data
  const qc = useQueryClient()
  const idleHours = me?.session_idle_hours

  useEffect(() => {
    if (!idleHours) return
    let shown = false
    const check = () => {
      const left = minutesLeftToWarn(lastApiActivity(), Date.now(), idleHours)
      if (left === null) {
        if (shown) toast.dismiss(ID)
        shown = false
        return
      }
      shown = true
      toast(
        left > 1
          ? tr('Votre session se ferme dans {n} minutes, faute d’activité.', { n: left })
          : left === 1
            ? tr('Votre session se ferme dans une minute, faute d’activité.')
            : // Délai passé (0.9.2) : plus de « dans une minute », la fin est là
              tr('Votre session se termine, faute d’activité.'),
        {
          id: ID,
          duration: Infinity,
          action: {
            label: tr('Rester connecté'),
            onClick: () => {
              void api.auth.me().then(
                (fresh) => {
                  qc.setQueryData(['me'], fresh)
                  toast.dismiss(ID)
                  // L'avertissement se ferme : la session est prolongée (pas de notification de plus, plafond de l'inventaire)
                  shown = false
                },
                () => undefined,
              )
            },
          },
        },
      )
    }
    const timer = window.setInterval(check, CHECK_MS)
    return () => {
      window.clearInterval(timer)
      toast.dismiss(ID)
    }
  }, [idleHours, qc])

  return null
}
