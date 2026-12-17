import { plainText } from './richText'
import { coded } from './codes'
import { tr } from './i18n'

/**
 * Dossier de comité : les projets qu'une personne ne lit pas (« Projet non visible ») sont
 * regroupés en une seule ligne, comptée, au lieu de N lignes identiques (audit élus 0.1.11, A8 ;
 * N36). Le serveur ne livre déjà rien d'eux : le regroupement ne révèle rien de plus.
 */
export function splitHidden<T extends { hidden: boolean }>(lines: T[]): { shown: T[]; hidden: number } {
  const shown = lines.filter((l) => !l.hidden)
  return { shown, hidden: lines.length - shown.length }
}

/** Écart en semaines : un vrai signe moins pour une avance, « +n » pour un retard. */
export function weeksLabel(n: number): string {
  return n > 0 ? `+${n}` : `−${Math.abs(n)}`
}

/**
 * Écart de la fin déclarée au plan validé de l'arbitrage, sans « d'avance » : un projet en grosse mer
 * dont l'arbitrage a repoussé la fin lisait « 9 sem. d'avance » à côté d'une fin projetée qui glisse
 * (audit 0.1.18, DSI A5, direction A3).
 */
export function planGapLabel(n: number): string {
  return n > 0 ? tr('fin {n} sem. après le plan validé', { n }) : tr('fin {n} sem. avant le plan validé', { n: -n })
}

/** Pourquoi un projet est inscrit au comité (N38), en clair. */
export function reasonLabel(code: string): string {
  switch (code) {
    case 'rough':
      return tr('Grosse mer')
    case 'swell':
      return tr('Houle')
    case 'protected':
      return tr('Date protégée menacée')
    case 'slipped':
      return tr('Fin reculée depuis le lancement')
    case 'late':
      return tr('Écart au plan validé')
    case 'pending':
      return tr('Décision attendue')
    default:
      return tr('Choisi par le pilote')
  }
}

type WithDecisions = { code?: string | null; name: string; hidden: boolean; masked: boolean; pending: { question: string; due_date: string; recipient: string }[] }

/**
 * Les décisions attendues du dossier, une par ligne, à coller dans le compte rendu (N38). Seules
 * celles des projets que la personne lit : le serveur n'en livre pas d'autres.
 */
export function decisionsText(lines: WithDecisions[], dayLabel: (iso: string) => string): string {
  return lines
    .filter((l) => !l.hidden && !l.masked)
    .flatMap((l) =>
      l.pending.map((p) => `- ${coded(l)} : ${plainText(p.question)} (${tr('le {d}', { d: dayLabel(p.due_date) })}${p.recipient ? `, ${tr('décision de {who}', { who: p.recipient })}` : ''})`),
    )
    .join('\n')
}
