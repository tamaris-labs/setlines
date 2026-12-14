import { Extension, InputRule } from '@tiptap/core'

/** Saisie Markdown d'un lien (D5) : « [texte](https://…) » devient un lien dès la parenthèse fermée. */
const MARKDOWN_LINK = /\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)$/

export const MarkdownLink = Extension.create({
  name: 'markdownLink',
  addInputRules() {
    return [
      new InputRule({
        find: MARKDOWN_LINK,
        handler: ({ state, range, match }) => {
          const link = state.schema.marks.link
          if (!link) return null
          state.tr.replaceWith(range.from, range.to, state.schema.text(match[1], [link.create({ href: match[2] })]))
        },
      }),
    ]
  },
})
