/**
 * Largeur de la colonne des tâches du Gantt (#149) : les noms longs étaient tronqués à 320 px.
 * Par défaut, la colonne s'ajuste au nom le plus long (largeur estimée), dans des bornes qui
 * laissent toujours voir les barres ; sur ordinateur, on peut l'élargir ou la réduire en tirant
 * son bord, et la largeur choisie est gardée dans le navigateur. Au téléphone, rien ne change.
 */

export const LABEL_MIN = 150
const LABEL_DEFAULT_MAX = 420
/** Part maximale de la largeur visible laissée aux noms, pour garder les barres à l'écran. */
const SHARE_MAX = 0.7
const SHARE_DEFAULT = 0.45

/** Bornes d'une largeur choisie à la main. */
export function clampLabelWidth(width: number, available: number): number {
  const max = Math.max(LABEL_MIN, Math.round(available * SHARE_MAX))
  return Math.round(Math.min(max, Math.max(LABEL_MIN, width)))
}

/**
 * Largeur par défaut : le nom le plus long, plus la place des commandes de la ligne
 * (`extraPx` : retrait, crayon, avancement), sans dépasser 420 px ni 45 % de l'écran.
 */
export function defaultLabelWidth(names: readonly string[], available: number, { charPx = 7.6, extraPx = 150 } = {}): number {
  const longest = names.reduce((m, n) => Math.max(m, [...n].length), 0)
  const wanted = Math.max(260, extraPx + longest * charPx)
  const max = Math.max(LABEL_MIN, Math.min(LABEL_DEFAULT_MAX, available * SHARE_DEFAULT))
  return Math.round(Math.min(max, Math.max(LABEL_MIN, wanted)))
}

const KEY = 'setline.gantt.labelWidth'

/** Largeur gardée par ce navigateur, ou null (stockage indisponible ou valeur invalide). */
export function readLabelWidth(storage: Pick<Storage, 'getItem'> | undefined = safeStorage()): number | null {
  try {
    const v = Number(storage?.getItem(KEY))
    return Number.isFinite(v) && v >= LABEL_MIN ? v : null
  } catch {
    return null
  }
}

export function storeLabelWidth(width: number | null, storage: Pick<Storage, 'setItem' | 'removeItem'> | undefined = safeStorage()): void {
  try {
    if (width === null) storage?.removeItem(KEY)
    else storage?.setItem(KEY, String(Math.round(width)))
  } catch {
    // Navigation privée, stockage bloqué : la largeur vaut pour la page seulement
  }
}

function safeStorage(): Storage | undefined {
  try {
    return typeof localStorage === 'undefined' ? undefined : localStorage
  } catch {
    return undefined
  }
}
