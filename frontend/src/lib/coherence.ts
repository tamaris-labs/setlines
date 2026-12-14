import type { PeakView, Project, ProjectPatch, Visibility } from '../api'
import { visibilityLabel, visibilityMeaning } from './access'
import { dateTime } from './format'
import { tr } from './i18n'

/**
 * Actions qui touchent la cohérence d'un projet sans rien supprimer (B-39, rc.26, #180).
 * Même règle que les suppressions (`components/ui/confirm.tsx`), un niveau de plus :
 * - « nom » : clore un projet (Terminé, Arrêté), changer de chef de projet, retirer son propre
 *   accès. Le nom du projet (ou de l'organisation) se ressaisit en minuscules (`askTyped`) ;
 * - « confirmer » : une confirmation qui nomme l'objet et l'effet (visibilité, méthode, plan de
 *   référence validé, retrait d'un membre ou d'une dépendance, fermeture de session) ;
 * - « annuler » : un geste, puis « Annuler » dans la notification (le reste de la fiche).
 * L'inventaire complet est contrôlé par `lib/deletions.test.ts`.
 */
export type Weight = 'nom' | 'confirmer' | 'annuler'

const CLOSED: Project['status'][] = ['done', 'stopped']
const statusName: Record<Project['status'], string> = {
  draft: tr('En préparation'),
  active: tr('Actif'),
  suspended: tr('Suspendu'),
  stopped: tr('Arrêté'),
  done: tr('Terminé'),
}
const closedness: Record<Visibility, number> = { open: 0, restricted: 1, confidential: 2 }

type Current = Pick<Project, 'name' | 'status' | 'manager' | 'visibility'>

export function changeWeight(p: Current, body: ProjectPatch): Weight {
  if (body.status !== undefined && body.status !== p.status && CLOSED.includes(body.status)) return 'nom'
  if (body.manager !== undefined && (p.manager ?? '').trim() && (body.manager ?? '').trim() !== (p.manager ?? '').trim()) return 'nom'
  if (body.visibility !== undefined && body.visibility !== p.visibility) return 'confirmer'
  if (body.method !== undefined) return 'confirmer'
  return 'annuler'
}

export interface Ask {
  title: string
  text: string
  action: string
}

/** Valider un arbitrage remplace le plan de référence (B-39) : la confirmation nomme celui qu'il remplace. */
export function replacedBaseline(previous: PeakView['baseline']): string {
  if (!previous) return tr('Ce sera le premier plan validé de l’organisation.')
  return previous.author
    ? tr('Il remplace le plan validé du {when}, par {author}.', { when: dateTime(previous.created_at), author: previous.author })
    : tr('Il remplace le plan validé du {when}.', { when: dateTime(previous.created_at) })
}

/** Le texte de la confirmation : il nomme le projet et ce que la modification entraîne. */
/** `peak` : l'organisation a l'arbitrage ; sans lui (taille Équipe), la clôture n'en parle pas (0.2.1, E1). */
export function changeAsk(p: Current, body: ProjectPatch, peak = true): Ask | null {
  const weight = changeWeight(p, body)
  if (weight === 'annuler') return null
  if (body.status !== undefined && weight === 'nom') {
    const to = body.status
    return {
      title: tr('Passer « {name} » à l’état {status} ?', { name: p.name, status: statusName[to].toLowerCase() }),
      text:
        !peak
          ? tr('Le projet quitte l’agenda, Mon travail et les contrôles de qualité. Ses données restent consultables et il peut être rouvert.')
          : to === 'done'
          ? tr('Le projet ne consomme plus de capacité dans l’arbitrage, quitte l’agenda et les contrôles de qualité. Ses données restent consultables et il peut être rouvert.')
          : tr('Le projet est arrêté avant son terme : il libère sa capacité dans l’arbitrage, quitte l’agenda et les contrôles de qualité. Ses données restent consultables et il peut être rouvert.'),
      action: to === 'done' ? tr('Clore le projet') : tr('Arrêter le projet'),
    }
  }
  if (body.manager !== undefined && weight === 'nom') {
    const next = (body.manager ?? '').trim()
    return {
      title: next ? tr('Confier « {name} » à {manager} ?', { name: p.name, manager: next }) : tr('Retirer le chef de projet de « {name} » ?', { name: p.name }),
      text: next
        ? tr('{before} n’est plus chef de projet de « {name} » : les rapports, les relances et l’arbitrage nomment désormais {manager}. Les rôles dans l’équipe ne changent pas.', { before: p.manager, name: p.name, manager: next })
        : tr('{before} n’est plus chef de projet de « {name} », et personne ne le remplace : les rapports et les relances n’ont plus de responsable nommé.', { before: p.manager, name: p.name }),
      action: tr('Changer de chef de projet'),
    }
  }
  if (body.visibility !== undefined) {
    const narrower = closedness[body.visibility] > closedness[p.visibility]
    return {
      title: tr('Rendre « {name} » {visibility} ?', { name: p.name, visibility: visibilityLabel[body.visibility].toLowerCase() }),
      text: narrower
        ? tr('{meaning}. Les personnes qui le lisaient seulement par l’ancienne visibilité le perdent : il leur devient introuvable. L’équipe du projet garde son accès.', { meaning: visibilityMeaning[body.visibility] })
        : tr('{meaning}. Le projet devient lisible par plus de personnes, montants et risques compris selon leur rôle.', { meaning: visibilityMeaning[body.visibility] }),
      action: tr('Changer la visibilité'),
    }
  }
  return null
}
