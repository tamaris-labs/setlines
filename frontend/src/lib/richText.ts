/**
 * Texte enrichi des objets (0.1.14) : une mise en page légère, saisie en texte et rendue à
 * l'affichage, jamais de HTML. Module pur, testé.
 *
 * - `## Titre` en début de ligne ; `- élément` ou `1. élément` pour une liste ;
 * - `**gras**`, `*italique*` ;
 * - `[libellé](https://…)` ou une adresse seule pour un lien (http et https seulement) ;
 * - `![nom](piece:<id>)` pour une image rangée en pièce jointe de l'objet.
 */
export interface TextPart {
  text: string
  /** Présent pour une adresse : toujours http ou https */
  href?: string
}

export type Inline =
  | { kind: 'text'; text: string }
  | { kind: 'link'; text: string; href: string }
  | { kind: 'bold' | 'italic'; children: Inline[] }
  | { kind: 'image'; id: string; alt: string }

export type Block =
  | { kind: 'paragraph'; lines: Inline[][] }
  | { kind: 'heading'; content: Inline[] }
  | { kind: 'list'; ordered: boolean; items: Inline[][] }

const URL = /\bhttps?:\/\/[^\s<>"'«»]+/gi
/** Ponctuation qui suit une adresse dans une phrase, et qui n'en fait pas partie */
const TRAILING = /[.,;:!?)\]…]+$/
const ID = '[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
const TOKEN = new RegExp(
  [
    `!\\[([^\\]\\n]*)\\]\\(piece:(${ID})\\)`, // image
    '\\[([^\\]\\n]+)\\]\\((https?:\\/\\/[^\\s)]+)\\)', // lien nommé
    '\\*\\*([^*\\n]+?)\\*\\*', // gras
    '(?<![\\w*])\\*([^*\\s][^*\\n]*?)\\*(?![\\w*])', // italique
    "\\bhttps?:\\/\\/[^\\s<>\"'«»]+", // adresse seule
  ].join('|'),
  'gi',
)

export function linkParts(text: string): TextPart[] {
  const parts: TextPart[] = []
  let last = 0
  for (const match of text.matchAll(URL)) {
    const raw = match[0]
    const url = raw.replace(TRAILING, '')
    const start = match.index ?? 0
    if (!url || !/^https?:\/\/[^/]/i.test(url)) continue
    if (start > last) parts.push({ text: text.slice(last, start) })
    parts.push({ text: url, href: url })
    last = start + url.length
  }
  if (last < text.length) parts.push({ text: text.slice(last) })
  return parts
}

function pushText(out: Inline[], text: string) {
  if (!text) return
  const prev = out[out.length - 1]
  if (prev?.kind === 'text') prev.text += text
  else out.push({ kind: 'text', text })
}

/** Une ligne : gras, italique, liens, images */
export function parseInline(text: string): Inline[] {
  const out: Inline[] = []
  let last = 0
  for (const m of text.matchAll(TOKEN)) {
    const start = m.index ?? 0
    let end = start + m[0].length
    let node: Inline
    if (m[2]) node = { kind: 'image', id: m[2].toLowerCase(), alt: m[1].trim() }
    else if (m[4]) node = { kind: 'link', text: m[3], href: m[4] }
    else if (m[5]) node = { kind: 'bold', children: parseInline(m[5]) }
    else if (m[6]) node = { kind: 'italic', children: parseInline(m[6]) }
    else {
      const url = m[0].replace(TRAILING, '')
      if (!/^https?:\/\/[^/]/i.test(url)) continue
      end = start + url.length
      node = { kind: 'link', text: url, href: url }
    }
    pushText(out, text.slice(last, start))
    out.push(node)
    last = end
  }
  pushText(out, text.slice(last))
  return out
}

const HEADING = /^#{1,3}\s+(.*)$/
const BULLET = /^\s*[-*•]\s+(.*)$/
const NUMBERED = /^\s*\d{1,3}[.)]\s+(.*)$/

/** Le texte en blocs : paragraphes, titres, listes */
export function parseRich(text: string | null | undefined): Block[] {
  const blocks: Block[] = []
  let paragraph: Inline[][] | null = null
  let list: { ordered: boolean; items: Inline[][] } | null = null
  const close = () => {
    if (paragraph) blocks.push({ kind: 'paragraph', lines: paragraph })
    if (list) blocks.push({ kind: 'list', ...list })
    paragraph = null
    list = null
  }
  for (const line of (text ?? '').replace(/\r\n?/g, '\n').split('\n')) {
    const heading = HEADING.exec(line)
    const bullet = BULLET.exec(line)
    const numbered = bullet ? null : NUMBERED.exec(line)
    if (!line.trim()) close()
    else if (heading) {
      close()
      blocks.push({ kind: 'heading', content: parseInline(heading[1].trim()) })
    } else if (bullet || numbered) {
      const ordered = Boolean(numbered)
      if (paragraph || (list && list.ordered !== ordered)) close()
      list ??= { ordered, items: [] }
      list.items.push(parseInline(((bullet ?? numbered) as RegExpExecArray)[1]))
    } else {
      if (list) close()
      paragraph ??= []
      paragraph.push(parseInline(line))
    }
  }
  close()
  return blocks
}

function inlineText(nodes: Inline[]): string {
  return nodes
    .map((n) => (n.kind === 'text' || n.kind === 'link' ? n.text : n.kind === 'image' ? '' : inlineText(n.children)))
    .join('')
}

/** Le texte sans sa mise en page : aperçu, nom lu, recherche */
export function plainText(text: string | null | undefined): string {
  if (isHtml(text)) return htmlToText(text as string)
  return parseRich(text)
    .map((b) =>
      b.kind === 'paragraph' ? b.lines.map(inlineText).join('\n') : b.kind === 'heading' ? inlineText(b.content) : b.items.map(inlineText).join('\n'),
    )
    .join('\n')
}

/** Identifiants des images d'un texte */
export function imageIds(text: string | null | undefined): string[] {
  const ids: string[] = []
  const walk = (nodes: Inline[]) => {
    for (const n of nodes) {
      if (n.kind === 'image') ids.push(n.id)
      else if (n.kind === 'bold' || n.kind === 'italic') walk(n.children)
    }
  }
  for (const b of parseRich(text)) {
    if (b.kind === 'paragraph') b.lines.forEach(walk)
    else if (b.kind === 'heading') walk(b.content)
    else b.items.forEach(walk)
  }
  return ids
}

/** Ce que le texte reçoit pour une image envoyée */
export function imageMarkup(id: string, filename: string): string {
  const alt = filename.replace(/\.[a-z0-9]+$/i, '').replace(/[[\]\n]/g, ' ').trim()
  return `![${alt}](piece:${id})`
}

/** Première ligne utile d'un texte long, pour un aperçu sur une carte */
export function excerpt(text: string | null | undefined, max = 120): string {
  const flat = plainText(text).replace(/\s+/g, ' ').trim()
  return flat.length > max ? `${flat.slice(0, max - 1).trimEnd()}…` : flat
}

/** Mise en forme d'une sélection dans une zone de saisie : texte et nouvelle sélection */
export interface Edit {
  value: string
  start: number
  end: number
}

export function formatSelection(value: string, start: number, end: number, action: 'bold' | 'list' | 'heading' | 'link'): Edit {
  const selected = value.slice(start, end)
  if (action === 'bold') {
    const inner = selected || 'texte'
    const next = `${value.slice(0, start)}**${inner}**${value.slice(end)}`
    return { value: next, start: start + 2, end: start + 2 + inner.length }
  }
  if (action === 'link') {
    const label = selected || 'libellé'
    const url = 'https://'
    const next = `${value.slice(0, start)}[${label}](${url})${value.slice(end)}`
    const at = start + label.length + 3
    return { value: next, start: at, end: at + url.length }
  }
  // Liste et titre : sur les lignes entières de la sélection
  const lineStart = value.lastIndexOf('\n', start - 1) + 1
  const nl = value.indexOf('\n', end)
  const lineEnd = nl === -1 ? value.length : nl
  const lines = value.slice(lineStart, lineEnd).split('\n')
  const prefix = action === 'list' ? '- ' : '## '
  const strip = action === 'list' ? BULLET : HEADING
  const all = lines.every((l) => strip.test(l))
  const changed = lines.map((l) => (all ? l.replace(action === 'list' ? /^\s*[-*•]\s+/ : /^#{1,3}\s+/, '') : `${prefix}${l.replace(/^#{1,3}\s+|^\s*[-*•]\s+/, '')}`)).join('\n')
  const next = `${value.slice(0, lineStart)}${changed}${value.slice(lineEnd)}`
  return { value: next, start: lineStart, end: lineStart + changed.length }
}

/** Le texte est-il du HTML de l'éditeur (plutôt qu'un texte saisi avant) ? */
export function isHtml(text: string | null | undefined): boolean {
  return /^\s*<(p|h[1-3]|ul|ol|blockquote|div|img)[\s>/]/i.test(text ?? '')
}

const ENTITIES: Record<string, string> = { amp: '&', lt: '<', gt: '>', quot: '"', '#39': "'", nbsp: ' ' }

/** Texte simple d'un HTML de l'éditeur, sans navigateur : aperçu d'une carte, nom lu */
export function htmlToText(html: string): string {
  return html
    .replace(/<li[^>]*data-checked="true"[^>]*>/gi, '\n☑ ')
    .replace(/<li[^>]*data-checked="false"[^>]*>/gi, '\n☐ ')
    .replace(/<li[^>]*>/gi, '\n- ')
    .replace(/<br\s*\/?>/gi, '\n')
    .replace(/<\/(p|h[1-6]|li|ul|ol|div|blockquote)>/gi, '\n')
    .replace(/<[^>]+>/g, '')
    .replace(/&(amp|lt|gt|quot|#39|nbsp);/g, (_, e: string) => ENTITIES[e])
    .replace(/\n- \n/g, '\n- ')
    .replace(/[ \t]+\n/g, '\n')
    .replace(/\n{2,}/g, '\n')
    .trim()
}

