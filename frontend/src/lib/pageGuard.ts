import type { Access, Me } from '../api'
import { tr } from './i18n'
import { isShown, MODULE_NAME, MODULE_OF_PAGE, type ModuleId } from './modules'
import type { Page } from './router'

/**
 * Refus lisibles (rc.25, B-29, S-32) : une page réservée affiche son refus au lieu de rendre une
 * page vide ou de revenir en silence à l'accueil. Ce n'est qu'une présentation : l'API refuse de
 * toute façon (`tests/test_rights.py`).
 */

/** Seuls les membres de l'organisation créent ou importent un projet (ni invités ni prestataires). */
export const canCreateProject = (me: Pick<Me, 'is_member'>): boolean => me.is_member

/**
 * Message de refus de la page pour cette personne ; null si elle y a droit (ou si la page n'est
 * pas réservée). Les pages d'administration sont refusées à qui n'administre pas.
 */
export function pageDenial(
  page: Page,
  me: Pick<Me, 'is_member' | 'is_admin'> & Partial<Pick<Me, 'can_arbitrate' | 'can_read_peak' | 'can_read_committees'>>,
): string | null {
  if ((page === 'new' || page === 'import') && !canCreateProject(me))
    return tr('Cette page est réservée aux membres de l’organisation : un invité ou un prestataire ne crée pas de projet.')
  // Pages des membres (#311, FON-08) : un invité ou un prestataire lit pourquoi, au lieu d'un
  // retour muet à son accueil ; Équipes et Comités suivent la même règle (R6, 0.2.1)
  const membersOnly: Page[] = ['quality', 'map', 'plan', 'lineup', 'request', 'procurement', 'teams', 'team', 'committees']
  if (membersOnly.includes(page) && !me.is_member) return tr('Cette page est réservée aux membres de l’organisation.')
  // Refus dit avant tout appel (R6, 0.2.1) : l'écran ne demande plus ce que l'API refuserait
  // L'atelier et l'historique des arbitrages suivent l'Arbitrage : un seul message, jamais deux (0.3.1)
  if ((page === 'peak' || page === 'workshop' || page === 'decisions') && me.can_arbitrate === false && !me.can_read_peak)
    return tr('L’arbitrage est réservé à qui pilote un portefeuille ou l’organisation.')
  if (page === 'committees' && me.can_read_committees === false)
    return tr('Les comités sont réservés à leurs membres et à qui pilote leur périmètre.')
  if ((page === 'setup' || page === 'feedback' || page === 'crew') && !me.is_admin)
    return tr('Cette page est réservée à l’administration de l’organisation.')
  return null
}

/** Écrans dont le nom diffère de leur fonction (Qualité et Comités relèvent de la Gouvernance) */
const SCREEN_NAME: Partial<Record<Page, string>> = { quality: tr('Qualité'), committees: tr('Comités') }

/**
 * Écran d'un module masqué, ouvert par son adresse (#327) : il ne s'ouvre pas, et dit pourquoi.
 * Une vue de projet renvoie à la fiche du projet. Rien n'est supprimé, aucun droit ne change.
 */
export function moduleDenial(
  page: Page,
  id: string | undefined,
  hidden: Set<string>,
  me: Pick<Me, 'is_admin'>,
): { title: string; message: string; back?: { href: string; label: string } } | null {
  if (isShown({ page }, hidden)) return null
  const module = MODULE_OF_PAGE[page] as ModuleId | undefined
  const name = module ? MODULE_NAME[module] : undefined
  // Le titre porte le nom de l'écran demandé (« Qualité »), pas celui de la fonction qui l'abrite (« Gouvernance »)
  const screen = SCREEN_NAME[page]
  const admin = me.is_admin ? ' ' + tr('Vous pouvez l’activer dans Réglages, Fonctions de l’organisation.') : ''
  const project = id && page.startsWith('project-')
  return {
    title: (screen ?? name) ? tr('{name} : fonction non activée', { name: screen ?? name }) : tr('Fonction non activée'),
    message: (name ? (screen && screen !== name ? tr('L’écran « {screen} » relève de la fonction « {name} », qui n’est pas activée dans votre organisation.', { screen, name }) : tr('La fonction « {name} » n’est pas activée dans votre organisation.', { name })) : tr('Cette fonction n’est pas activée dans votre organisation.')) + admin,
    back: project
      ? { href: `#/projets/${id}`, label: tr('Ouvrir la fiche du projet') }
      : me.is_admin
        ? { href: '#/parametrage', label: tr('Ouvrir les Réglages') }
        : undefined,
  }
}

/**
 * « Annuler » et « Rétablir » du planning : pour qui modifie le planning. Un contributeur, qui ne
 * met à jour que l'avancement, ne les voit qu'une fois un changement fait ; la lecture seule
 * jamais.
 */
export function showHistoryControls(access: Pick<Access, 'can_edit' | 'can_update_progress'> | undefined, hasHistory: boolean): boolean {
  if (!access) return false
  return access.can_edit || (access.can_update_progress && hasHistory)
}
