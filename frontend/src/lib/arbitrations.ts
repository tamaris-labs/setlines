import { plainText } from './richText'
import type { ArbitrationDraft, ArbitrationOption, ArbitrationStatus } from '../api'
import { euros } from './format'
import { tr } from './i18n'

/** Question d'un comité, précédée du montant d'une demande d'investissement (0.8.2). */
export function pendingTitle(p: { question: string; investment?: boolean; amount?: number | null }): string {
  const q = plainText(p.question)
  if (!p.investment) return q
  return p.amount != null ? tr('Investissement de {amount} : {question}', { amount: euros(p.amount), question: q }) : tr('Investissement : {question}', { question: q })
}

export const statusLabel: Record<ArbitrationStatus, string> = {
  pending: tr('En attente'),
  decided: tr('Tranchée'),
  deferred: tr('Renvoyée en instance'),
  withdrawn: tr('Retirée'),
}

export const statusTone = { pending: 'accent', decided: 'calm', deferred: 'swell', withdrawn: 'neutral' } as const

/** Impacts d'une option, en une ligne : « Délai +2 mois · Coût +12 000 € · Charge -20 jours ». */
export function impactLine(o: ArbitrationOption): string {
  // « Délai aucun » : une valeur « aucun » se dit « Aucun délai » (en anglais « No delay »)
  const none = (v: string) => /^(aucun|aucune|néant|none|nil)$/i.test(v.trim())
  return [
    o.delay && (none(o.delay) ? tr('Aucun délai') : tr('Délai {delay}', { delay: o.delay })),
    o.cost && (none(o.cost) ? tr('Aucun coût') : tr('Coût {cost}', { cost: o.cost })),
    o.load && (none(o.load) ? tr('Aucune charge') : tr('Charge {load}', { load: o.load })),
  ]
    .filter(Boolean)
    .join(' · ')
}

/** Demande d'investissement (0.8.2) : les trois options fixes, dans l'ordre du serveur. */
export const INVESTMENT_OPTIONS = ['Engager', 'Différer', 'Refuser'] as const

/** Libellé d'option affiché : les options fixes d'un investissement se traduisent, pas les autres. */
export const optionLabel = (investment: boolean | undefined, label: string) => (investment ? tr(label) : label)

/** Le brouillon en demande d'investissement : options fixes, sans recommandation d'avance. */
export function asInvestment(d: ArbitrationDraft): ArbitrationDraft {
  return { ...d, kind: 'investment', options: INVESTMENT_OPTIONS.map((label) => ({ label })), recommended: null }
}

/** Ce qui manque pour envoyer la demande, ou null si elle est prête. */

export function draftProblem(d: ArbitrationDraft, today: string): string | null {
  if (!d.recipient_id && !d.body_id) return tr('Choisissez le destinataire')
  if (plainText(d.question).trim().length < 5) return tr('Posez la question')
  if (d.kind === 'investment' && !(d.amount && d.amount > 0)) return tr('Indiquez le montant demandé')
  if (d.options.length < 2) return tr('Proposez au moins deux options')
  if (d.options.some((o) => !o.label.trim())) return tr('Chaque option a un libellé')
  if (!d.due_date) return tr('Fixez l\'échéance')
  if (d.due_date < today) return tr('L\'échéance ne peut pas être passée')
  return null
}

/** Nettoie le brouillon avant envoi : textes taillés, impacts vides retirés. */
export function cleanDraft(d: ArbitrationDraft): ArbitrationDraft {
  const t = (v?: string | null) => (v ?? '').trim() || null
  // Une personne ou une instance, jamais les deux (0.5.3)
  const target = d.body_id ? { recipient_id: null, body_id: d.body_id } : { recipient_id: d.recipient_id, body_id: null }
  return {
    ...d,
    ...target,
    question: d.question.trim(),
    amount: d.kind === 'investment' ? (d.amount ?? null) : null,
    rationale: t(d.rationale),
    options: d.options.map((o) => ({ label: o.label.trim(), delay: t(o.delay), cost: t(o.cost), load: t(o.load) })),
  }
}
