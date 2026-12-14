import { tr } from './i18n'
import { PRODUIT } from './produit'
/** Courriel prêt à envoyer à l'éditeur : rien ne part sans que la personne l'envoie elle-même. */
export function editorMail(email: string, version: string, title: string, markdown: string): string {
  const body = tr('{slice}\n\n— Setlines {version}', { slice: markdown.slice(0, 1800), version })
  return `mailto:${email}?subject=${encodeURIComponent(`[${PRODUIT}] ${title}`)}&body=${encodeURIComponent(body)}`
}
