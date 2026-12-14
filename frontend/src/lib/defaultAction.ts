import { tr } from './i18n'

/**
 * Règle des actions par défaut (0.8.3, étude design-0.8 § 5, formulation de l'ergonome) : l'action
 * par défaut d'un écran est ce qui attend la personne quand cela existe, sinon la création propre
 * à l'écran ; un seul bouton plein, à place constante.
 *
 * Ce qui attend la personne, par ordre :
 * 1. décider : les arbitrages qu'elle a à rendre (`GET /me/arbitrations`, suppléance comprise) ;
 * 2. envoyer sa semaine, quand un projet l'attend (l'envoi se rattrape, l'arbitrage a quelqu'un
 *    qui attend la réponse) ;
 * 3. donner la météo d'un projet resté sans nouvelles ;
 * 4. mettre à jour ses tâches (contributeur) : son geste propre sur la fiche d'un projet.
 * Rien de tout cela : `null`, la création propre à l'écran ou le « + » de saisie rapide.
 *
 * Un compte inconnu (encore en chargement, ou en erreur) vaut zéro : l'écran garde son action
 * suivante, et passe à « Décider » une fois le compte connu ; jamais « Décider · 0 ».
 */
export type DefaultKind = 'decide' | 'sendWeek' | 'weather' | 'myTasks'

export interface Waiting {
  /** Arbitrages à rendre ; `null` ou `undefined` : compte inconnu */
  decide?: number | null
  sendWeek?: boolean
  /** Météo à donner : projet sans nouvelles, et la personne la donne */
  weather?: boolean
  myTasks?: boolean
}

const ORDER: DefaultKind[] = ['decide', 'sendWeek', 'weather', 'myTasks']

const waiting = (w: Waiting, kind: DefaultKind) => (kind === 'decide' ? (w.decide ?? 0) > 0 : Boolean(w[kind]))

/** L'action pleine de l'écran, ou `null` : rien n'attend la personne. */
export function defaultAction(w: Waiting): DefaultKind | null {
  return ORDER.find((kind) => waiting(w, kind)) ?? null
}

/** Ce qui attend aussi la personne, après l'action pleine : en boutons secondaires ou dans « … ». */
export function otherWaiting(w: Waiting): DefaultKind[] {
  const first = defaultAction(w)
  return ORDER.filter((kind) => kind !== first && waiting(w, kind))
}

/**
 * « Décider · 3 » : libellé visible, et nom accessible qui commence par lui et dit le compte en
 * mots (« Décider, 3 arbitrages vous attendent »), sans libellé nouveau.
 */
export function decideLabels(count: number): { label: string; ariaLabel: string } {
  const said = count > 1 ? tr('{n} arbitrages vous attendent', { n: count }) : tr('1 arbitrage vous attend')
  return { label: `${tr('Décider')} · ${count}`, ariaLabel: `${tr('Décider')}, ${said}` }
}
