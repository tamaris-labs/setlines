import { useMutation } from '@tanstack/react-query'
import { useEffect } from 'react'

import { api } from '../api'
import { fileStem, printableHtml } from '../lib/assistant'
import { download } from '../lib/download'
import { Rich } from './AssistantPanel'
import { Button } from './ui/Button'
import { toast } from './ui/toast'
import { tr } from '../lib/i18n'

export interface RenderedDoc {
  title: string
  text: string
}

/**
 * Volet de rendu (rc.14) : une note, un tableau ou un audit de l'assistant, mis en forme à côté
 * de la conversation et exportable (Markdown, Word, impression ou PDF). Rien n'est enregistré.
 */
export function RenderPane({ doc, onClose }: { doc: RenderedDoc; onClose: () => void }) {
  const stem = fileStem(doc.title)
  const word = useMutation({
    mutationFn: () => api.ai.renderDocx(doc.title, doc.text),
    onSuccess: (blob) => download(blob, `${stem}.docx`),
    onError: (e: Error) => toast.error(e.message),
  })

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const print = () => {
    const w = window.open('', '_blank', 'noopener=no')
    if (!w) {
      toast.error(tr('Fenêtre d’impression bloquée par le navigateur'))
      return
    }
    w.document.write(printableHtml(doc.title, doc.text))
    w.document.close()
    w.focus()
    w.print()
  }

  return (
    <section
      data-render-pane
      aria-label={tr('Document de l’assistant')}
      className="sl-pop fixed inset-0 z-60 flex flex-col bg-surface text-ink shadow-pop lg:inset-auto lg:top-4 lg:right-[452px] lg:bottom-20 lg:w-[min(720px,calc(100vw-490px))] lg:rounded-ui lg:border lg:border-line"
    >
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3">
        <h2 className="m-0 min-w-0 truncate text-[length:var(--sl-panel-title)] font-display-style">{doc.title}</h2>
        <div className="flex flex-wrap items-center gap-1">
          <Button size="sm" variant="ghost" onClick={() => navigator.clipboard?.writeText(doc.text).then(() => toast.success(tr('Copié')))}>{tr('Copier')}</Button>
          <Button size="sm" variant="ghost" onClick={() => download(new Blob([doc.text], { type: 'text/markdown' }), `${stem}.md`)}>{tr('Markdown')}</Button>
          <Button size="sm" variant="ghost" disabled={word.isPending} onClick={() => word.mutate()}>{tr('Word')}</Button>
          <Button size="sm" variant="ghost" onClick={print}>{tr('Imprimer ou PDF')}</Button>
          <Button size="sm" variant="ghost" onClick={onClose} aria-label={tr('Fermer le document')}>
            ✕
          </Button>
        </div>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5">
        <Rich text={doc.text} />
      </div>
    </section>
  )
}
