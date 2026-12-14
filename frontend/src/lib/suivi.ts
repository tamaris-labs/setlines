/**
 * Suivi interne de la console : les documents du dépôt, copiés sur le serveur, à lire sans liens
 * Markdown ni marques de code. Module pur.
 */

/** Texte lisible : « [notes](versions/x.md) » → « notes », cases à cocher en toutes lettres. */
export function readable(text: string): string {
  return text
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/`([^`]*)`/g, '$1')
    .replace(/^(\s*)[-*]\s+\[\s\]\s+/gm, '$1- À faire : ')
    .replace(/^(\s*)[-*]\s+\[x\]\s+/gim, '$1- Fait : ')
}

const level = (line: string) => /^(#{1,6})\s/.exec(line)?.[1].length ?? 0

/** Une section d'un document, de son titre au titre suivant de même niveau. */
export function section(text: string, heading: string): string {
  const lines = text.replace(/\r/g, '').split('\n')
  const start = lines.findIndex((l) => level(l) > 0 && l.replace(/^#+\s+/, '').trim() === heading)
  if (start < 0) return ''
  const depth = level(lines[start])
  const rest = lines.slice(start + 1)
  const end = rest.findIndex((l) => level(l) > 0 && level(l) <= depth)
  return (end < 0 ? rest : rest.slice(0, end)).join('\n').trim()
}

/** Les sections de deuxième niveau ou plus qui contiennent le mot cherché, sans tenir compte des accents. */
export function sectionsWith(text: string, term: string): string {
  const fold = (s: string) =>
    s
      .normalize('NFD')
      .replace(/[̀-ͯ]/g, '')
      .toLowerCase()
  const wanted = fold(term.trim())
  if (!wanted) return text
  const parts: string[][] = [[]]
  for (const line of text.replace(/\r/g, '').split('\n')) {
    if (level(line) >= 2) parts.push([])
    parts[parts.length - 1].push(line)
  }
  return parts
    .filter((p) => fold(p.join('\n')).includes(wanted))
    .map((p) => p.join('\n').trim())
    .join('\n\n')
}
