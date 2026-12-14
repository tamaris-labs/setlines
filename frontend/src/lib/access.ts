import type { Access, AccountType, Role } from '../api'
import { tr } from './i18n'

/** Libellés de la section 8 bis, toujours au singulier. */
export const roleLabel: Record<Role, string> = {
  admin: tr('Administrateur'),
  pilot: tr('Pilote'),
  manager: tr('Responsable'),
  contributor: tr('Contributeur'),
  reader: tr('Lecteur'),
}

export const accountLabel: Record<AccountType, string> = {
  member: tr('Membre'),
  guest: tr('Invité'),
  vendor: tr('Prestataire'),
}

export const visibilityLabel = {
  open: tr('Ouvert'),
  restricted: tr('Restreint'),
  confidential: tr('Confidentiel'),
} as const

export const visibilityMeaning = {
  open: tr('Visible par tous les membres de l’organisation'),
  restricted: tr('Visible par son équipe, les pilotes et la direction au-dessus'),
  confidential: tr('Visible par son équipe seulement ; les pilotes voient une ligne masquée'),
} as const

/** Rôles proposés selon le type de compte (le plafond de la section 8 bis). */
export const rolesFor: Record<AccountType, Role[]> = {
  member: ['reader', 'contributor', 'manager', 'pilot', 'admin'],
  guest: ['reader', 'contributor', 'manager'],
  vendor: ['reader', 'contributor'],
}

const level: Record<Role, number> = { reader: 1, contributor: 2, manager: 3, pilot: 4, admin: 5 }
export const atLeast = (role: Role | null | undefined, wanted: Role) =>
  role != null && level[role] >= level[wanted]

/** Accès complet : valeur par défaut des tests et des données sans droits joints. */
export const FULL_ACCESS: Access = {
  role: 'admin',
  can_edit: true,
  can_update_progress: true,
  can_check_milestones: true,
  can_see_amounts: true,
  can_see_risks: true,
  can_manage_team: true,
  can_rank: true,
  vendor_view: false,
}
