import {
  IconAlignCenter,
  IconAlignJustified,
  IconAlignLeft,
  IconAlignRight,
  IconArrowBackUp,
  IconArrowForwardUp,
  IconBold,
  IconCheck,
  IconCode,
  IconSourceCode,
  IconItalic,
  IconLink,
  IconList,
  IconListCheck,
  IconListNumbers,
  IconPalette,
  IconPhoto,
  IconStrikethrough,
  IconUnderline,
  IconX,
} from '@tabler/icons-react'
import Image from '@tiptap/extension-image'
import { TaskItem, TaskList } from '@tiptap/extension-list'
import TextAlign from '@tiptap/extension-text-align'
import { Color, TextStyle } from '@tiptap/extension-text-style'
import { Placeholder } from '@tiptap/extensions'
import { EditorContent, useEditor, useEditorState, type Editor } from '@tiptap/react'
import StarterKit from '@tiptap/starter-kit'
import { useEffect, useRef, useState, type CSSProperties, type FocusEvent, type ReactNode } from 'react'

import { api, type ImageTarget, type NamedRef } from '../../api'
import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'
import { TEXT_COLORS, toHtml } from '../../lib/richHtml'
import { MarkdownLink } from './markdownLink'
import { ListTyping, looksLikeLog } from './listTyping'
import { insertMention, matching, mentionQuery } from '../../lib/thread'
import { imageUrl } from './RichText'
import { RICH_TEXT_FRAME } from './richTextFrame'
import { toast } from './toast'

const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/gif', 'image/webp']

/** Touche reçue : celle du navigateur ; `preventDefault` l'arrête avant l'éditeur */
export interface EditorKey {
  key: string
  ctrlKey: boolean
  metaKey: boolean
  shiftKey: boolean
  defaultPrevented: boolean
  preventDefault(): void
}

interface Props {
  value: string
  /** HTML de l'éditeur ; chaîne vide quand il n'y a rien */
  onChange: (html: string) => void
  /** Objet qui range les images : sans lui, pas d'image (objet pas encore créé) */
  images?: ImageTarget
  /** Le focus quitte l'éditeur (zone, barre d'outils et choix de fichier compris) */
  onLeave?: () => void
  onKeyDown?: (e: EditorKey) => void
  /** Personnes à mentionner par « @ » (messages des échanges) */
  mentionable?: NamedRef[]
  onMention?: (person: NamedRef) => void
  placeholder?: string
  id?: string
  rows?: number
  autoFocus?: boolean
  className?: string
  'aria-label'?: string
  'aria-describedby'?: string
  'aria-invalid'?: boolean
  'aria-required'?: boolean
}

const COLOR_LABEL: Record<(typeof TEXT_COLORS)[number], string> = {
  accent: tr('Bleu'),
  calm: tr('Vert'),
  swell: tr('Orange'),
  rough: tr('Rouge'),
  muted: tr('Gris'),
}

function ToolButton({ label, active, onClick, children, disabled }: { label: string; active?: boolean; onClick: () => void; children: ReactNode; disabled?: boolean }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      aria-pressed={active}
      disabled={disabled}
      onMouseDown={(e) => e.preventDefault()}
      onClick={onClick}
      className={cn(
        'inline-flex size-[max(var(--sl-target-min),2rem)] shrink-0 items-center justify-center rounded-ui-xs text-muted hover:bg-sunken hover:text-ink disabled:opacity-40 sm:size-8',
        active && 'bg-accent-soft text-accent hover:bg-accent-soft hover:text-accent',
      )}
    >
      {children}
    </button>
  )
}

const Sep = () => <span aria-hidden="true" className="mx-0.5 h-5 w-px shrink-0 bg-line" />

function Toolbar({ editor, onImage, linkOpen, setLinkOpen }: { editor: Editor; onImage?: () => void; linkOpen: boolean; setLinkOpen: (o: boolean) => void }) {
  const s = useEditorState({
    editor,
    selector: ({ editor: e }) => ({
      bold: e.isActive('bold'),
      italic: e.isActive('italic'),
      underline: e.isActive('underline'),
      strike: e.isActive('strike'),
      bullet: e.isActive('bulletList'),
      ordered: e.isActive('orderedList'),
      task: e.isActive('taskList'),
      code: e.isActive('code'),
      codeBlock: e.isActive('codeBlock'),
      link: e.isActive('link'),
      level: ([1, 2, 3] as const).find((l) => e.isActive('heading', { level: l })) ?? 0,
      align: (['center', 'right', 'justify'] as const).find((a) => e.isActive({ textAlign: a })) ?? 'left',
      color: (e.getAttributes('textStyle').color as string | undefined) ?? '',
      undo: e.can().undo(),
      redo: e.can().redo(),
    }),
  })
  const [colors, setColors] = useState(false)
  const chain = () => editor.chain().focus()
  const icon = { size: 18, stroke: 1.75, 'aria-hidden': true } as const
  return (
    <>
    <div role="toolbar" aria-label={tr('Mise en forme')} className="flex flex-wrap items-center gap-0.5 border-b border-line px-1 py-1">
      <select
        aria-label={tr('Style du paragraphe')}
        value={s.level}
        onChange={(e) => {
          const level = Number(e.target.value) as 0 | 1 | 2 | 3
          if (level) chain().setHeading({ level }).run()
          else chain().setParagraph().run()
        }}
        className="h-8 shrink-0 rounded-ui-xs border border-line bg-surface px-1.5 text-[length:var(--sl-text-small)] text-ink"
      >
        <option value={0}>{tr('Texte')}</option>
        <option value={1}>{tr('Titre 1')}</option>
        <option value={2}>{tr('Titre 2')}</option>
        <option value={3}>{tr('Titre 3')}</option>
      </select>
      <Sep />
      <ToolButton label={tr('Gras (Ctrl+B)')} active={s.bold} onClick={() => chain().toggleBold().run()}><IconBold {...icon} /></ToolButton>
      <ToolButton label={tr('Italique (Ctrl+I)')} active={s.italic} onClick={() => chain().toggleItalic().run()}><IconItalic {...icon} /></ToolButton>
      <ToolButton label={tr('Souligné (Ctrl+U)')} active={s.underline} onClick={() => chain().toggleUnderline().run()}><IconUnderline {...icon} /></ToolButton>
      <ToolButton label={tr('Barré')} active={s.strike} onClick={() => chain().toggleStrike().run()}><IconStrikethrough {...icon} /></ToolButton>
      <ToolButton label={tr('Code (Ctrl+E)')} active={s.code} onClick={() => chain().toggleCode().run()}><IconCode {...icon} /></ToolButton>
      <ToolButton label={tr('Couleur du texte')} active={Boolean(s.color) || colors} onClick={() => setColors((o) => !o)}>
        <IconPalette {...icon} style={s.color ? ({ color: s.color } as CSSProperties) : undefined} />
      </ToolButton>
      <Sep />
      <ToolButton label={tr('Liste à puces')} active={s.bullet} onClick={() => chain().toggleBulletList().run()}><IconList {...icon} /></ToolButton>
      <ToolButton label={tr('Liste numérotée')} active={s.ordered} onClick={() => chain().toggleOrderedList().run()}><IconListNumbers {...icon} /></ToolButton>
      <ToolButton label={tr('Liste de cases à cocher')} active={s.task} onClick={() => chain().toggleTaskList().run()}><IconListCheck {...icon} /></ToolButton>
      <ToolButton label={tr('Bloc de code')} active={s.codeBlock} onClick={() => chain().toggleCodeBlock().run()}><IconSourceCode {...icon} /></ToolButton>
      <Sep />
      <ToolButton label={tr('Aligner à gauche')} active={s.align === 'left'} onClick={() => chain().setTextAlign('left').run()}><IconAlignLeft {...icon} /></ToolButton>
      <ToolButton label={tr('Centrer')} active={s.align === 'center'} onClick={() => chain().setTextAlign('center').run()}><IconAlignCenter {...icon} /></ToolButton>
      <ToolButton label={tr('Aligner à droite')} active={s.align === 'right'} onClick={() => chain().setTextAlign('right').run()}><IconAlignRight {...icon} /></ToolButton>
      <ToolButton label={tr('Justifier')} active={s.align === 'justify'} onClick={() => chain().setTextAlign('justify').run()}><IconAlignJustified {...icon} /></ToolButton>
      <Sep />
      <ToolButton label={tr('Lien (Ctrl+K)')} active={s.link || linkOpen} onClick={() => setLinkOpen(!linkOpen)}><IconLink {...icon} /></ToolButton>
      {onImage && <ToolButton label={tr('Insérer une image (ou la coller, ou la glisser dans le texte)')} onClick={onImage}><IconPhoto {...icon} /></ToolButton>}
      <Sep />
      <ToolButton label={tr('Annuler (Ctrl+Z)')} disabled={!s.undo} onClick={() => chain().undo().run()}><IconArrowBackUp {...icon} /></ToolButton>
      <ToolButton label={tr('Rétablir (Ctrl+Y)')} disabled={!s.redo} onClick={() => chain().redo().run()}><IconArrowForwardUp {...icon} /></ToolButton>
    </div>
    {/* Les couleurs s'ouvrent en ligne sous la barre, comme le lien : rien n'est rogné quand la barre défile */}
    {colors && (
      <div role="group" aria-label={tr('Couleur du texte')} className="sl-rte-colors flex flex-wrap items-center gap-2 border-b border-line px-2 py-1.5">
        <button type="button" title={tr('Couleur du texte normale')} aria-label={tr('Couleur du texte normale')} onMouseDown={(e) => e.preventDefault()} onClick={() => { chain().unsetColor().run(); setColors(false) }} className="flex size-7 items-center justify-center rounded-full border border-line-strong bg-surface text-ink">
          <IconX size={14} aria-hidden="true" />
        </button>
        {TEXT_COLORS.map((c) => (
          <button
            key={c}
            type="button"
            title={COLOR_LABEL[c]}
            aria-label={COLOR_LABEL[c]}
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => { chain().setColor(`var(--sl-${c})`).run(); setColors(false) }}
            className="size-7 rounded-full border border-line"
            style={{ background: `var(--sl-${c})` }}
          />
        ))}
      </div>
    )}
    </>
  )
}

function LinkField({ editor, onClose }: { editor: Editor; onClose: () => void }) {
  const [url, setUrl] = useState((editor.getAttributes('link').href as string | undefined) ?? 'https://')
  const apply = () => {
    const href = url.trim()
    if (!href || href === 'https://') editor.chain().focus().extendMarkRange('link').unsetLink().run()
    else if (!/^https?:\/\/[^/\s]/i.test(href)) return toast.error(tr('Une adresse commence par http:// ou https://'))
    else if (editor.state.selection.empty && !editor.isActive('link'))
      editor.chain().focus().insertContent({ type: 'text', text: href, marks: [{ type: 'link', attrs: { href } }] }).run()
    else editor.chain().focus().extendMarkRange('link').setLink({ href }).run()
    onClose()
  }
  return (
    <div className="flex items-center gap-1 border-b border-line px-2 py-1">
      <input
        autoFocus
        aria-label={tr('Adresse du lien')}
        value={url}
        onChange={(e) => setUrl(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter') {
            e.preventDefault()
            apply()
          }
          if (e.key === 'Escape') {
            e.preventDefault()
            onClose()
            editor.commands.focus()
          }
        }}
        className="h-8 min-w-0 flex-1 rounded-ui-xs border border-line-strong bg-surface px-2 text-ink"
      />
      <ToolButton label={tr('Valider le lien')} onClick={apply}><IconCheck size={18} aria-hidden="true" /></ToolButton>
      {editor.isActive('link') && (
        <ToolButton label={tr('Retirer le lien')} onClick={() => { editor.chain().focus().extendMarkRange('link').unsetLink().run(); onClose() }}>
          <IconX size={18} aria-hidden="true" />
        </ToolButton>
      )}
    </div>
  )
}

/**
 * Éditeur de texte enrichi (0.1.14), TipTap : édition visuelle et barre d'icônes (style,
 * gras, italique, souligné, barré, couleur, listes, alignement, lien, image, annuler). Une
 * image collée, glissée ou choisie part en pièce jointe de l'objet. Un seul éditeur pour tous
 * les objets ; le texte s'enregistre en HTML, filtré à l'affichage. Au téléphone et sur tablette
 * (retour du 15 novembre), la zone est seule au repos, sur deux lignes ; la barre d'outils vient
 * avec la saisie, sur une ligne qui défile (`.sl-rte` dans index.css).
 */
export function RichTextEditor({
  value,
  onChange,
  images,
  onLeave,
  onKeyDown,
  mentionable,
  onMention,
  placeholder,
  id,
  rows = 4,
  autoFocus,
  className,
  ...aria
}: Props) {
  const file = useRef<HTMLInputElement>(null)
  const picking = useRef(false)
  const emitted = useRef(value)
  const [sending, setSending] = useState(0)
  const [linkOpen, setLinkOpen] = useState(false)
  const [mention, setMention] = useState<{ query: string; active: number } | null>(null)
  // Les gestionnaires de l'éditeur sont créés une fois : ils lisent les dernières valeurs ici
  const latest = useRef({ onKeyDown, images, mentionable, onMention, mention })
  latest.current = { onKeyDown, images, mentionable, onMention, mention }

  const upload = async (files: File[], at?: number) => {
    const target = latest.current.images
    if (!target) return
    const ok = files.filter((f) => IMAGE_TYPES.includes(f.type))
    if (files.length && !ok.length) toast.error(tr('Seules les images PNG, JPEG, GIF ou WebP s’insèrent dans le texte'))
    for (const f of ok) {
      setSending((n) => n + 1)
      try {
        const saved = await api.images.upload(target, f)
        const node = { type: 'image', attrs: { src: imageUrl(saved.id), alt: saved.filename.replace(/\.[a-z0-9]+$/i, '') } }
        if (at !== undefined) editorRef.current?.chain().focus().insertContentAt(at, node).run()
        else editorRef.current?.chain().focus().insertContent(node).run()
      } catch (e) {
        toast.error((e as Error).message)
      } finally {
        setSending((n) => n - 1)
      }
    }
  }

  const pick = (editor: Editor, person: NamedRef) => {
    const { from } = editor.state.selection
    const before = editor.state.doc.textBetween(Math.max(0, from - 80), from, '\n', '\n')
    const q = mentionQuery(before, before.length)
    if (!q) return
    const typed = before.length - q.start
    const inserted = insertMention('', 0, 0, person).text
    editor.chain().focus().insertContentAt({ from: from - typed, to: from }, inserted).run()
    latest.current.onMention?.(person)
    setMention(null)
  }

  const editorRef = useRef<Editor | null>(null)
  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        heading: { levels: [1, 2, 3] },
        // Code en ligne (`…`) et bloc de code (```), pour les équipes de développement (D5)
        codeBlock: { HTMLAttributes: { spellcheck: 'false' } },
        horizontalRule: false,
        link: { openOnClick: false, autolink: true, protocols: ['http', 'https'], HTMLAttributes: { rel: 'noopener noreferrer nofollow', target: '_blank' } },
      }),
      Image.configure({ inline: false, allowBase64: false }),
      TaskList,
      TaskItem.configure({ nested: true }),
      TextStyle,
      Color,
      TextAlign.configure({ types: ['heading', 'paragraph'] }),
      Placeholder.configure({ placeholder: placeholder ?? '' }),
      MarkdownLink,
      ListTyping,
    ],
    content: toHtml(value),
    autofocus: autoFocus ? 'end' : false,
    editorProps: {
      attributes: {
        class: 'sl-rich ProseMirror px-2.5 py-2',
        role: 'textbox',
        'aria-multiline': 'true',
        ...(id ? { id } : {}),
        ...(aria['aria-label'] ? { 'aria-label': aria['aria-label'] } : {}),
        // Dans un Field, le libellé nomme la zone (RGAA 11.1, 0.9.1) : `for` n'atteint pas un div éditable
        ...(id && !aria['aria-label'] ? { 'aria-labelledby': `${id}-label` } : {}),
        ...(aria['aria-describedby'] ? { 'aria-describedby': aria['aria-describedby'] } : {}),
        ...(aria['aria-invalid'] ? { 'aria-invalid': 'true' } : {}),
        ...(aria['aria-required'] ? { 'aria-required': 'true' } : {}),
      },
      handlePaste: (_view, event) => {
        const files = Array.from(event.clipboardData?.files ?? [])
        // Journal collé dans une liste (D22) : il en sort, en bloc de code
        const text = event.clipboardData?.getData('text/plain') ?? ''
        const editor = editorRef.current
        if (!files.length && !event.clipboardData?.getData('text/html') && editor?.isActive('listItem') && looksLikeLog(text)) {
          event.preventDefault()
          editor.chain().focus().clearNodes().insertContent({ type: 'codeBlock', content: [{ type: 'text', text: text.split(String.fromCharCode(13)).join('') }] }).run()
          return true
        }
        if (!latest.current.images || !files.some((f) => f.type.startsWith('image/'))) return false
        event.preventDefault()
        void upload(files)
        return true
      },
      handleDrop: (view, event) => {
        const files = Array.from(event.dataTransfer?.files ?? [])
        if (!latest.current.images || !files.length) return false
        event.preventDefault()
        const at = view.posAtCoords({ left: event.clientX, top: event.clientY })?.pos
        void upload(files, at)
        return true
      },
      handleKeyDown: (_view, event) => {
        const { mention: m, mentionable: people } = latest.current
        const suggestions = m && people ? matching(people, m.query) : []
        if (suggestions.length && m) {
          if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
            event.preventDefault()
            setMention({ ...m, active: (m.active + (event.key === 'ArrowDown' ? 1 : suggestions.length - 1)) % suggestions.length })
            return true
          }
          if (event.key === 'Enter' || event.key === 'Tab') {
            event.preventDefault()
            if (editorRef.current) pick(editorRef.current, suggestions[Math.min(m.active, suggestions.length - 1)])
            return true
          }
          if (event.key === 'Escape') {
            setMention(null)
            return true
          }
        }
        if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
          event.preventDefault()
          setLinkOpen(true)
          return true
        }
        latest.current.onKeyDown?.(event)
        return event.defaultPrevented
      },
    },
    onUpdate: ({ editor: e }) => {
      const html = e.isEmpty ? '' : e.getHTML()
      emitted.current = html
      onChange(html)
    },
    onSelectionUpdate: ({ editor: e }) => {
      if (!latest.current.mentionable) return
      const { from } = e.state.selection
      const before = e.state.doc.textBetween(Math.max(0, from - 80), from, '\n', '\n')
      const q = mentionQuery(before, before.length)
      setMention(q ? { query: q.query, active: 0 } : null)
    },
  })
  editorRef.current = editor

  // Valeur changée hors de l'éditeur (envoi d'un message, « Repartir du RIDA ») : on la reprend
  useEffect(() => {
    if (!editor || value === emitted.current) return
    emitted.current = value
    editor.commands.setContent(toHtml(value), { emitUpdate: false })
  }, [value, editor])

  // Choix de fichier annulé : le focus revient à l'éditeur, sans valider la saisie en cours
  useEffect(() => {
    const input = file.current
    if (!input) return
    const cancel = () => {
      picking.current = false
      editor?.commands.focus()
    }
    input.addEventListener('cancel', cancel)
    return () => input.removeEventListener('cancel', cancel)
  }, [images, editor])

  const leave = (e: FocusEvent<HTMLDivElement>) => {
    if (picking.current || sending) return
    if (e.relatedTarget && e.currentTarget.contains(e.relatedTarget as Node)) return
    setMention(null)
    onLeave?.()
  }

  const suggestions = mention && mentionable ? matching(mentionable, mention.query) : []
  if (!editor) return null
  return (
    <div
      className={cn(RICH_TEXT_FRAME, 'text-ink focus-within:border-focus', className)}
      onBlur={leave}
    >
      <Toolbar
        editor={editor}
        linkOpen={linkOpen}
        setLinkOpen={setLinkOpen}
        onImage={
          images
            ? () => {
                picking.current = true
                file.current?.click()
              }
            : undefined
        }
      />
      {linkOpen && <LinkField editor={editor} onClose={() => setLinkOpen(false)} />}
      <EditorContent editor={editor} className="sl-rte-zone cursor-text overflow-y-auto" style={{ '--sl-rte-min': `${rows * 1.6 + 1}em`, maxHeight: '60vh' } as CSSProperties} />
      {sending > 0 && <span role="status" className="px-2.5 pb-1.5 text-[length:var(--sl-text-min)] text-muted">{tr('Envoi de l’image…')}</span>}
      {suggestions.length > 0 && mention && (
        <ul role="listbox" aria-label={tr('Personnes à mentionner')} className="absolute bottom-full left-2 z-20 m-0 mb-1 flex min-w-56 list-none flex-col rounded-ui-sm border border-line bg-surface p-1 shadow-pop">
          {suggestions.map((p, i) => (
            <li key={p.id} role="option" aria-selected={i === mention.active}>
              <button type="button" onMouseDown={(e) => { e.preventDefault(); pick(editor, p) }} className={cn('w-full rounded px-2 py-1 text-left hover:bg-sunken', i === mention.active && 'bg-sunken')}>
                {p.name}
              </button>
            </li>
          ))}
        </ul>
      )}
      {images && (
        <input
          ref={file}
          type="file"
          accept={IMAGE_TYPES.join(',')}
          multiple
          hidden
          onChange={(e) => {
            picking.current = false
            const chosen = Array.from(e.target.files ?? [])
            e.target.value = ''
            void upload(chosen)
          }}
        />
      )}
    </div>
  )
}
