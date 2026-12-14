/**
 * Actions compactes des écrans de détail (rc.18, lot RK, maquettes validées le 3 novembre) : une
 * action principale, celle de l'étape en cours ; le reste derrière l'icône d'actions, rangé en
 * décisions, réglages, exports. Module pur : l'écran relie chaque clé à son geste. Le serveur reste
 * l'arbitre des droits ; ici, un profil sans droit d'édition n'obtient ni action principale ni décision.
 */
import type { MeetingStatus, RequestStatus } from '../api'
import { nextStatuses } from './lineup'
import type { ActionGroup } from './pageActions'
import { tr } from './i18n'

export interface ScreenAction<K extends string = string> {
  key: K
  label: string
  /** Libellé d'un mot au téléphone, dans la barre du haut. */
  short?: string
  group?: ActionGroup
}

export interface ScreenPlan<K extends string = string> {
  primary: ScreenAction<K> | null
  menu: ScreenAction<K>[]
}

export type MeetingKey = 'freeze' | 'close' | 'ics' | 'pdf' | 'pptx'

/** Séance : prévue, on la tient ; tenue, on valide le compte rendu ; validée, il reste les exports. */
/** `pptx` : export PowerPoint ouvert (version Pro avec licence, 0.6.0) ; absent : non. */
export function meetingActions(m: { status: MeetingStatus; canEdit: boolean; isMember: boolean; pptx?: boolean }): ScreenPlan<MeetingKey> {
  const freeze: ScreenAction<MeetingKey> = { key: 'freeze', label: tr('Tenir la séance'), short: tr('Tenir'), group: 'decision' }
  const close: ScreenAction<MeetingKey> = { key: 'close', label: tr('Valider le compte rendu'), short: tr('Valider'), group: 'decision' }
  let primary: ScreenAction<MeetingKey> | null = null
  const menu: ScreenAction<MeetingKey>[] = []
  if (m.canEdit && m.status === 'planned') {
    primary = freeze
    menu.push(close)
  } else if (m.canEdit && m.status === 'held') primary = close
  menu.push({ key: 'ics', label: tr('Ajouter à mon agenda (.ics)'), group: 'export' })
  if (m.isMember) {
    menu.push({ key: 'pdf', label: tr('Exporter le support en PDF'), group: 'export' })
    if (m.pptx) menu.push({ key: 'pptx', label: tr('Exporter le support en PowerPoint · Pro'), group: 'export' })
  }
  return { primary, menu }
}

export type RequestKey = RequestStatus | 'create' | 'simulate'

export const decisionLabel: Record<RequestStatus, string> = {
  submitted: tr('Déposer'),
  review: tr('Mettre en instruction'),
  arbitration: tr('Présenter à l’arbitrage'),
  accepted: tr('Accepter'),
  rejected: tr('Refuser'),
  on_hold: tr('Mettre en attente'),
  withdrawn: tr('Retirer'),
}

/**
 * Demande : à arbitrer ou en instruction, « Accepter… » ; acceptée, « Créer le projet » pour qui le
 * peut ; déposée ou en attente, « Mettre en instruction… ». Les autres décisions vont dans le menu,
 * puis la simulation dans Arbitrage. Chaque décision ouvre sa confirmation, d'où les points.
 */
export function requestActions(r: {
  status: RequestStatus
  projectId: string | null
  canInstruct: boolean
  canCreateProject: boolean
  canSimulate: boolean
  /** Estimation complète et arbitrage ouvert : « Présenter à l’arbitrage… » passe devant « Accepter… » */
  readyForArbitration?: boolean
  /** À compléter (P2, 0.6.5) : ni instruction, ni arbitrage, ni acceptation proposés */
  incomplete?: boolean
}): ScreenPlan<RequestKey> {
  const blocked: RequestStatus[] = r.incomplete ? ['review', 'arbitration', 'accepted'] : []
  const next = (r.canInstruct ? nextStatuses({ status: r.status, project_id: r.projectId }) : []).filter((s) => !blocked.includes(s))
  const decision = (s: RequestStatus): ScreenAction<RequestKey> => ({ key: s, label: decisionLabel[s], group: 'decision' })
  let primary: ScreenAction<RequestKey> | null = null
  // En instruction et estimée : l'arbitrage d'abord, pour ne pas accepter sans arbitrer (audit 0.1.18, DSI M1)
  if (r.status === 'review' && r.readyForArbitration && next.includes('arbitration'))
    primary = { key: 'arbitration', label: tr('Présenter à l’arbitrage…'), short: tr('Présenter'), group: 'decision' }
  else if (next.includes('accepted')) primary = { key: 'accepted', label: tr('Accepter…'), short: tr('Accepter'), group: 'decision' }
  else if (r.canCreateProject && !r.projectId) primary = { key: 'create', label: tr('Créer le projet'), short: tr('Créer'), group: 'decision' }
  else if ((r.status === 'submitted' || r.status === 'on_hold') && next.includes('review'))
    primary = { key: 'review', label: tr('Mettre en instruction…'), short: tr('Mettre en instruction'), group: 'decision' }
  const menu = next.filter((s) => s !== primary?.key).map(decision)
  if (r.canInstruct && r.canSimulate) menu.push({ key: 'simulate', label: tr('Simuler dans Arbitrage'), group: 'setting' })
  return { primary, menu }
}

/**
 * Kanban : réglage des colonnes pour qui modifie le projet. « Prendre la tâche suivante » reste sur la ligne
 * du flux, au téléphone aussi (0.1.13) : dans la barre du haut, il écrasait le nom du projet.
 */
export function boardActions(b: { canEdit: boolean; canPull?: boolean; mobile?: boolean }): ScreenPlan<'pull' | 'columns'> {
  return {
    primary: null,
    menu: b.canEdit ? [{ key: 'columns', label: tr('Colonnes et limites d’en-cours…'), group: 'setting' }] : [],
  }
}
