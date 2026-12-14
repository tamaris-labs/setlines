/**
 * Nouvelle version déployée pendant qu'un onglet ou l'application installée reste ouvert
 * (retour du 30 octobre, rc.4 : interface périmée sur téléphone jusqu'à la réouverture).
 * L'interface connaît son propre build (lib/build.ts) ou, à défaut, retient celui de l'API vu à
 * l'ouverture ; au retour sur l'onglet, et toutes les
 * dix minutes, elle le compare. Dès qu'une nouvelle version est vue, le prochain changement
 * d'écran recharge la page sur l'écran demandé (rien n'est en cours de saisie à ce moment) ;
 * d'ici là, une notification propose de recharger tout de suite.
 */
import { useEffect } from 'react'

import { api } from '../api'
import { toast } from '../components/ui/toast'
import { UI_BUILD } from './build'
import { tr } from './i18n'

/** Une version différente de celle de l'ouverture ; jamais en développement. */
export function isNewVersion(opened: string | null, now: string | null): boolean {
  return Boolean(opened && now && opened !== now && opened !== 'dev' && now !== 'dev')
}

const EVERY = 10 * 60_000
const KEY = 'setline-reloaded-for'

function reloadedFor(): string | null {
  try {
    return sessionStorage.getItem(KEY)
  } catch {
    return null
  }
}

function rememberReload(build: string | null) {
  try {
    if (build) sessionStorage.setItem(KEY, build)
  } catch {
    // stockage indisponible : le rechargement se fait quand même
  }
}

export function useNewVersion() {
  useEffect(() => {
    // Référence : le build de l'interface elle-même quand l'image le porte (un onglet ouvert
    // sur une ancienne interface le voit dès l'ouverture) ; sinon le premier build vu de l'API
    let opened: string | null = UI_BUILD !== 'dev' ? UI_BUILD : null
    let told = false
    const check = async () => {
      if (told || document.visibilityState !== 'visible') return
      const build = await api
        .health()
        .then((h) => h.build)
        .catch(() => null)
      if (opened === null) opened = build
      else if (isNewVersion(opened, build)) {
        told = true
        // Déjà rechargé pour ce build et toujours différent : l'interface servie n'est pas à jour
        // côté serveur ; recharger encore ne changerait rien (pas de boucle de rechargement)
        if (reloadedFor() === build) return
        const reload = () => {
          rememberReload(build)
          window.location.reload()
        }
        // Changer d'écran charge la nouvelle version, sans perdre une saisie en cours
        window.addEventListener('hashchange', reload, { once: true })
        toast(tr('Nouvelle version de Setlines'), {
          id: 'nouvelle-version',
          description: tr('Rechargez pour en profiter ; rien de ce qui est enregistré n’est perdu.'),
          action: { label: tr('Recharger'), onClick: reload },
          duration: Infinity,
        })
      }
    }
    void check()
    const timer = window.setInterval(check, EVERY)
    document.addEventListener('visibilitychange', check)
    return () => {
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', check)
    }
  }, [])
}
