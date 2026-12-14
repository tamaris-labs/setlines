/**
 * Échanges et documents (V1) : mentions, mise en forme des messages, tailles de fichiers.
 * Module pur. Le texte d'un message n'est jamais interprété comme du HTML.
 */
import type { NamedRef } from '../api'
import { tr, locale } from './i18n'

export function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} o`
  if (bytes < 1024 * 1024) return tr('{round} Ko', { round: Math.round(bytes / 1024) })
  return tr('{toLocaleString} Mo', { toLocaleString: (bytes / 1024 / 1024).toLocaleString(locale(), { maximumFractionDigits: 1 }) })
}

/** Mention en cours de saisie : le mot qui suit le dernier « @ » avant le curseur. */
export function mentionQuery(text: string, caret: number): { start: number; query: string } | null {
  const before = text.slice(0, caret)
  const m = /(^|\s)@([\p{L}\p{M}' -]{0,30})$/u.exec(before)
  if (!m) return null
  const query = m[2]
  if (query.includes('  ')) return null
  return { start: caret - query.length - 1, query }
}

export function matching(people: NamedRef[], query: string, limit = 6): NamedRef[] {
  const norm = (s: string) => s.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
  const q = norm(query.trim())
  return people.filter((p) => !q || norm(p.name).split(/\s+/).some((w) => w.startsWith(q)) || norm(p.name).startsWith(q)).slice(0, limit)
}

/** Remplace la mention en cours par « @Nom » suivi d'une espace. */
export function insertMention(text: string, start: number, caret: number, person: NamedRef): { text: string; caret: number } {
  const insert = `@${person.name} `
  return { text: text.slice(0, start) + insert + text.slice(caret), caret: start + insert.length }
}

/** Ne garder que les personnes dont la mention figure encore dans le texte. */
export function keptMentions(text: string, chosen: NamedRef[]): NamedRef[] {
  const seen = new Set<string>()
  return chosen.filter((p) => {
    if (seen.has(p.id) || !text.includes(`@${p.name}`)) return false
    seen.add(p.id)
    return true
  })
}

export type Segment = { text: string; kind?: 'mention' | 'link' }

/** Découpe un message : mentions connues et liens http(s) mis en valeur, le reste en texte. */
export function segments(body: string, mentions: NamedRef[]): Segment[] {
  const names = mentions.map((m) => `@${m.name}`).sort((a, b) => b.length - a.length)
  const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const parts = [...names.map(escape), 'https?://[^\\s<>"]+']
  const re = new RegExp(`(${parts.join('|')})`, 'g')
  const out: Segment[] = []
  let last = 0
  for (const m of body.matchAll(re)) {
    if (m.index > last) out.push({ text: body.slice(last, m.index) })
    out.push({ text: m[0], kind: m[0].startsWith('@') ? 'mention' : 'link' })
    last = m.index + m[0].length
  }
  if (last < body.length) out.push({ text: body.slice(last) })
  return out
}
