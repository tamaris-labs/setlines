import { lazy, Suspense, type ComponentProps } from 'react'

import { cn } from '../../lib/cn'
import type { RichTextEditor as Core } from './RichTextEditorCore'
import { RICH_TEXT_FRAME } from './richTextFrame'

export type { EditorKey } from './RichTextEditorCore'

/**
 * L'éditeur de texte enrichi (TipTap, `RichTextEditorCore`) n'est chargé qu'au premier champ
 * affiché (1.0.3) : il pesait près de la moitié du démarrage, que la plupart des écrans
 * n'utilisent pas. En attendant, un cadre de la même taille tient la place, sans saut.
 */
const Editor = lazy(() => import('./RichTextEditorCore').then((m) => ({ default: m.RichTextEditor })))

export function RichTextEditor(props: ComponentProps<typeof Core>) {
  const rows = props.rows ?? 4
  return (
    <Suspense
      fallback={
        <div
          aria-busy="true"
          className={cn(RICH_TEXT_FRAME, props.className)}
          style={{ minHeight: `${rows * 1.6 + 1}em` }}
        />
      }
    >
      <Editor {...props} />
    </Suspense>
  )
}
