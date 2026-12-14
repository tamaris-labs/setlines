import { useEffect, useState } from 'react'

/**
 * Une fiche ouverte vit dans l'adresse (audit du 1er novembre, U02) : « …/planning?tache=… ».
 * Ouvrir ajoute une entrée d'historique ; fermer, ou le bouton Retour (le geste retour au
 * téléphone), la referme ; Suivant et le rechargement la rouvrent ; un lien copié montre ce
 * qu'on voit.
 */

/** Adresse `hash` avec le paramètre `name` mis à `value`, ou retiré si `value` est null. */
export function withHashParam(hash: string, name: string, value: string | null): string {
  const [path, query = ''] = (hash || '#/').split('?')
  const params = new URLSearchParams(query)
  if (value === null) params.delete(name)
  else params.set(name, value)
  const rest = params.toString()
  return rest ? `${path}?${rest}` : path
}

/** Valeur courante du paramètre `name` de l'adresse, suivie à chaque navigation. */
export function useHashParam(name: string): string | null {
  const read = () => new URLSearchParams(window.location.hash.split('?')[1] ?? '').get(name)
  const [value, setValue] = useState<string | null>(read)
  useEffect(() => {
    const sync = () => setValue(read())
    window.addEventListener('hashchange', sync)
    window.addEventListener('popstate', sync)
    return () => {
      window.removeEventListener('hashchange', sync)
      window.removeEventListener('popstate', sync)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [name])
  return value
}

const MARK = 'setlineSheet'

/** Ouvre la fiche `value` : nouvelle entrée d'historique, que Retour referme. */
export function openHashParam(name: string, value: string) {
  const next = withHashParam(window.location.hash, name, value)
  if (next === window.location.hash) return
  const wasOpen = new URLSearchParams(window.location.hash.split('?')[1] ?? '').has(name)
  if (wasOpen) {
    // D'une fiche à une autre : on remplace, Retour ramène à l'écran sans fiche
    window.location.replace(next)
    return
  }
  window.location.hash = next
  try {
    window.history.replaceState({ ...(window.history.state ?? {}), [MARK]: true }, '')
  } catch {
    // historique indisponible : la fiche s'ouvre quand même
  }
}

/** Ferme la fiche : retour à l'entrée d'avant si c'est nous qui l'avons ouverte, sinon l'adresse
 * est simplement réécrite sans le paramètre (lien reçu, rechargement). */
export function closeHashParam(name: string) {
  const next = withHashParam(window.location.hash, name, null)
  if (next === window.location.hash) return
  if ((window.history.state as Record<string, unknown> | null)?.[MARK]) window.history.back()
  else window.location.replace(next)
}
