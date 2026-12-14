/**
 * Texte enrichi en HTML (0.1.14, éditeur TipTap) : conversion des textes déjà saisis, filtre de
 * ce qui s'affiche, texte simple pour un aperçu. Les textes saisis avant gardent leur forme
 * (texte simple ou mise en page légère de `richText.ts`) et s'affichent sans migration.
 */
import DOMPurify from 'dompurify'

import { isHtml, parseRich, type Inline } from './richText'
import { tr } from './i18n'

export { htmlToText, isHtml } from './richText'

const IMAGE_SRC = /^\/api\/attachments\/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
/** Couleurs du texte : celles du design, jamais une valeur libre */
export const TEXT_COLORS = ['accent', 'calm', 'swell', 'rough', 'muted'] as const
const STYLE = new RegExp(`^(text-align:\\s*(left|center|right|justify)|color:\\s*var\\(--sl-(${TEXT_COLORS.join('|')})\\))$`, 'i')

const escape = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')

function inlineHtml(nodes: Inline[]): string {
  return nodes
    .map((n) => {
      if (n.kind === 'text') return escape(n.text)
      if (n.kind === 'link') return `<a href="${escape(n.href)}">${escape(n.text)}</a>`
      if (n.kind === 'image') return `<img src="/api/attachments/${n.id}" alt="${escape(n.alt)}">`
      const tag = n.kind === 'bold' ? 'strong' : 'em'
      return `<${tag}>${inlineHtml(n.children)}</${tag}>`
    })
    .join('')
}

/** Un texte saisi avant l'éditeur (texte simple ou mise en page légère), en HTML */
export function legacyToHtml(text: string | null | undefined): string {
  return parseRich(text)
    .map((b) => {
      if (b.kind === 'heading') return `<h3>${inlineHtml(b.content)}</h3>`
      if (b.kind === 'list') {
        const tag = b.ordered ? 'ol' : 'ul'
        return `<${tag}>${b.items.map((i) => `<li><p>${inlineHtml(i)}</p></li>`).join('')}</${tag}>`
      }
      return `<p>${b.lines.map(inlineHtml).join('<br>')}</p>`
    })
    .join('')
}

/** Le HTML d'un texte, quelle que soit sa forme */
export function toHtml(text: string | null | undefined): string {
  return isHtml(text) ? (text as string) : legacyToHtml(text)
}

let purifier: ReturnType<typeof DOMPurify> | null = null

function instance() {
  if (purifier) return purifier
  purifier = DOMPurify(window)
  purifier.addHook('afterSanitizeAttributes', (node) => {
    const el = node as Element
    const tag = el.tagName?.toLowerCase()
    if (el.hasAttribute?.('style')) {
      const kept = (el.getAttribute('style') ?? '')
        .split(';')
        .map((s) => s.trim())
        .filter((s) => STYLE.test(s))
      if (kept.length) el.setAttribute('style', kept.join('; '))
      else el.removeAttribute('style')
    }
    if (tag === 'a') {
      const href = el.getAttribute('href') ?? ''
      if (!/^https?:\/\/[^/]/i.test(href)) el.removeAttribute('href')
      else {
        el.setAttribute('target', '_blank')
        el.setAttribute('rel', 'noopener noreferrer nofollow')
        // RGAA 13.2 (0.9.1) : l'ouverture dans un nouvel onglet est dite, au survol et aux lecteurs d'écran
        el.setAttribute('title', tr('S’ouvre dans un nouvel onglet'))
      }
    }
    if (tag === 'img') {
      // Seule une image rangée en pièce jointe s'affiche : jamais une image venue d'ailleurs
      if (!IMAGE_SRC.test(el.getAttribute('src') ?? '')) el.remove()
      else el.setAttribute('loading', 'lazy')
    }
    if (tag === 'input') {
      if (el.getAttribute('type') !== 'checkbox') el.remove()
      else el.setAttribute('disabled', '')
    }
  })
  return purifier
}

const CONFIG = {
  ALLOWED_TAGS: ['p', 'br', 'strong', 'b', 'em', 'i', 'u', 's', 'a', 'h1', 'h2', 'h3', 'ul', 'ol', 'li', 'img', 'span', 'label', 'input', 'div', 'blockquote', 'mark', 'code', 'pre'],
  ALLOWED_ATTR: ['href', 'src', 'alt', 'style', 'data-type', 'data-checked', 'type', 'checked'],
  ALLOW_DATA_ATTR: false,
}

function highlight(root: HTMLElement, names: string[]) {
  if (!names.length) return
  const pattern = new RegExp(`@(${names.map((n) => n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'g')
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
  const texts: Text[] = []
  while (walker.nextNode()) texts.push(walker.currentNode as Text)
  for (const t of texts) {
    const value = t.nodeValue ?? ''
    if (!pattern.test(value)) continue
    pattern.lastIndex = 0
    const frag = document.createDocumentFragment()
    let last = 0
    for (const m of value.matchAll(pattern)) {
      frag.append(value.slice(last, m.index))
      const span = document.createElement('span')
      span.className = 'sl-mention'
      span.textContent = m[0]
      frag.append(span)
      last = (m.index ?? 0) + m[0].length
    }
    frag.append(value.slice(last))
    t.replaceWith(frag)
  }
}

/** HTML sûr à afficher : balises, attributs, styles, liens et images filtrés (jamais de script) */
export function safeHtml(text: string | null | undefined, mentions: string[] = []): string {
  const clean = instance().sanitize(toHtml(text), { ...CONFIG, RETURN_DOM: true }) as HTMLElement
  highlight(clean, mentions)
  // RGAA 13.2 (0.9.2) : « (nouvel onglet) » est dit dans le nom du lien, pas seulement par l'infobulle
  for (const a of Array.from(clean.querySelectorAll('a[target]'))) {
    const hint = document.createElement('span')
    hint.className = 'sr-only'
    hint.textContent = ` ${tr('(nouvel onglet)')}`
    a.append(hint)
  }
  return clean.innerHTML
}
