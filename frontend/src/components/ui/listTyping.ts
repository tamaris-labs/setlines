import { Extension, InputRule } from '@tiptap/core'

/**
 * Éditeur (D22, 0.1.20). Dans une liste numérotée, taper « 2. » au début d'un élément ne crée pas
 * une liste dans la liste (« 2. 2. ») : le numéro est déjà là, la saisie l'efface.
 */
export const NUMBER_TYPED = /^\d+[.)]\s$/

export const ListTyping = Extension.create({
  name: 'listTyping',
  // Avant la règle de la liste numérotée, qui imbriquerait une nouvelle liste
  priority: 1000,
  addInputRules() {
    return [
      new InputRule({
        find: NUMBER_TYPED,
        handler: ({ state, range }) => {
          const { $from } = state.selection
          const inOrdered = $from.depth >= 3 && $from.node(-1).type.name === 'listItem' && $from.node(-2).type.name === 'orderedList'
          if (!inOrdered) return null
          state.tr.delete(range.from, range.to)
        },
      }),
    ]
  },
})

/** Texte collé qui ressemble à un journal ou à du code : plusieurs lignes, sans mise en forme. */
export function looksLikeLog(text: string): boolean {
  const lines = text.replace(/\r/g, '').split('\n').filter((l) => l.trim())
  if (lines.length < 2) return false
  return lines.some((l) => /^\s{2,}|\t|\d{2}:\d{2}:\d{2}|\b(error|warn|info|debug|exception|traceback)\b|[{};]$|^\s*at\s/i.test(l))
}
