import { useMemo } from 'react'

import { cn } from '../../lib/cn'
import { safeHtml } from '../../lib/richHtml'
import { isHtml } from '../../lib/richText'

/** Adresse d'une image rangée en pièce jointe : lue avec les droits de l'objet */
export const imageUrl = (id: string) => `/api/attachments/${id}`

/**
 * Texte long saisi par une personne (description, objectif, besoin, compte rendu, message…) :
 * titres, listes, gras, couleurs, alignement, liens et images, tels que l'éditeur les a écrits.
 * Le HTML est toujours filtré (`safeHtml`) ; un texte saisi avant l'éditeur est converti.
 */
export function RichText({ text, className, mentions }: { text: string; className?: string; mentions?: string[] }) {
  const html = useMemo(() => safeHtml(text, mentions), [text, mentions])
  return <div className={cn('sl-rich min-w-0 break-words', className)} dangerouslySetInnerHTML={{ __html: html }} />
}

/** Un texte court dans une ligne (action d'un risque, motif…) : sans saut de bloc */
export function RichLine({ text }: { text: string }) {
  const html = useMemo(() => safeHtml(isHtml(text) ? text : text.replace(/\s*\n\s*/g, ' ')), [text])
  return <span className="sl-rich sl-rich-line" dangerouslySetInnerHTML={{ __html: html }} />
}

/** Le texte demande-t-il des blocs (plusieurs paragraphes, liste, image) plutôt qu'une ligne ? */
export function isBlockText(text: string | null | undefined): boolean {
  if (!text) return false
  if (isHtml(text)) return (text.match(/<(p|h[1-3]|li)[\s>]/gi) ?? []).length > 1 || /<(img|ul|ol)[\s>]/i.test(text)
  return /\n/.test(text.trim()) || /!\[[^\]]*\]\(piece:/.test(text)
}
