/**
 * Codes lisibles des objets (0.8.4, `docs/plan-0.8.4.md`) : « P-12 », « T-4 », « DC-3 ».
 *
 * Mêmes préfixes que le serveur (`backend/app/core/codes.py`), qui renvoie déjà le code dans ses
 * réponses (`code`) : ce module sert aux objets dont l'interface n'a que le numéro (demandes) et à
 * reconnaître un code tapé dans la palette. Préfixes indépendants de la langue.
 */

export type CodeKind =
  | 'project' | 'task' | 'story' | 'risk' | 'decision' | 'action' | 'epic' | 'feature' | 'request'
  // Tous les objets cités (1.2.1), comme backend/app/core/codes.py : la palette les reconnaît
  | 'portfolio' | 'benefit' | 'committee' | 'meeting' | 'arbitration' | 'sprint' | 'increment' | 'contract' | 'purchase_order' | 'invoice'

const PREFIXES: Record<CodeKind, string> = {
  project: 'P',
  task: 'T',
  story: 'S',
  risk: 'R',
  decision: 'DC',
  action: 'A',
  epic: 'E',
  feature: 'F',
  request: 'D',
  portfolio: 'PF',
  benefit: 'B',
  committee: 'CO',
  meeting: 'SE',
  arbitration: 'DA',
  sprint: 'SP',
  increment: 'PI',
  contract: 'M',
  purchase_order: 'BC',
  invoice: 'FA',
}

const KINDS = Object.fromEntries(Object.entries(PREFIXES).map(([kind, prefix]) => [prefix, kind])) as Record<string, CodeKind>

// Préfixes de deux lettres d'abord (DC avant D, PF et PI avant P, BC avant B…) : l'alternative
// prend le premier qui convient
const PATTERN = new RegExp(`^\\s*(${Object.values(PREFIXES).sort((a, b) => b.length - a.length).join('|')})\\s*-?\\s*(\\d{1,9})\\s*$`, 'i')

/** « P-12 » ; rien sans numéro. */
export function formatCode(kind: CodeKind, number: number | null | undefined): string | null {
  return number ? `${PREFIXES[kind]}-${number}` : null
}

/** Le type et le numéro d'un code tapé (« p 12 », « dc-3 ») ; null si ce n'est pas un code. */
export function parseCode(text: string): { kind: CodeKind; number: number } | null {
  const m = PATTERN.exec(text)
  if (!m) return null
  const number = Number(m[2])
  return number > 0 ? { kind: KINDS[m[1].toUpperCase()], number } : null
}

/** Nom précédé de son code (1.2.0) : « T-45 Recette », le nom seul sans code ; comme `with_code` du serveur */
export function coded(item: { code?: string | null; name: string }): string {
  return item.code ? `${item.code} ${item.name}` : item.name
}
