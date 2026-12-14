// @vitest-environment jsdom
// Retour du téléphone A1 (0.8.5) : « Quand j ouvre d'un document dans un projet je ne peux pas le
// fermer sans refermer l appli ». Dans l'application installée, un document ne s'ouvre plus dans
// une fenêtre sans retour : une image s'ouvre dans un aperçu qui se ferme par « Fermer » et par le
// retour du téléphone, un autre document se télécharge. Dans le navigateur, rien ne change.
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative, resolve } from 'node:path'
import { act, type ReactNode } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { stubBrowser } from '../test/renderScreen'
import { openDocument } from '../lib/openDocument'
import { DocumentLink, DocumentViewerHost } from './DocumentLink'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let root: Root | null = null
let box: HTMLElement | null = null

/** Simule l'application installée (`display-mode: standalone`) ou le navigateur, au téléphone. */
function installed(on: boolean) {
  window.matchMedia = ((q: string) => ({ matches: (on && q.includes('standalone')) || /width < (64|40|48)rem/.test(q), media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as unknown as typeof window.matchMedia
}

async function mount(node: ReactNode) {
  box = document.createElement('div')
  document.body.appendChild(box)
  await act(async () => {
    root = createRoot(box!)
    root.render(node)
  })
}

beforeEach(() => stubBrowser(true))

afterEach(() => {
  act(() => root?.unmount())
  box?.remove()
  root = null
  box = null
  vi.restoreAllMocks()
})

const dialog = () => document.querySelector('[role="dialog"]') as HTMLElement | null

describe('ouvrir un document', () => {
  it('dans le navigateur : nouvel onglet, comme avant', () => {
    const open = vi.spyOn(window, 'open').mockReturnValue(null)
    openDocument({ url: '/api/attachments/1', filename: 'note.pdf' }, false)
    expect(open).toHaveBeenCalledWith('/api/attachments/1', '_blank', 'noopener')
  })

  it('application installée, PDF : téléchargé, aucune fenêtre ouverte', () => {
    const open = vi.spyOn(window, 'open').mockReturnValue(null)
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    openDocument({ url: '/api/attachments/2', filename: 'cahier.pdf' }, true)
    expect(open).not.toHaveBeenCalled()
    expect(click).toHaveBeenCalledTimes(1)
    const a = click.mock.contexts[0] as HTMLAnchorElement
    expect(a.getAttribute('download')).toBe('cahier.pdf')
    expect(a.getAttribute('href')).toBe('/api/attachments/2')
  })

  it('application installée, image : aperçu qui se ferme par le retour du téléphone', async () => {
    installed(true)
    const open = vi.spyOn(window, 'open').mockReturnValue(null)
    await mount(
      <>
        <DocumentLink url="/api/attachments/3" filename="plan.png">
          plan.png
        </DocumentLink>
        <DocumentViewerHost />
      </>,
    )
    const push = vi.spyOn(window.history, 'pushState')
    await act(async () => {
      box!.querySelector('a')!.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))
    })
    expect(open).not.toHaveBeenCalled()
    expect(push).toHaveBeenCalledTimes(1)
    expect(dialog()).not.toBeNull()
    expect(dialog()!.querySelector('img')!.getAttribute('src')).toBe('/api/attachments/3')
    // Retour du téléphone
    await act(async () => {
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    expect(dialog()).toBeNull()
  })

  it('application installée, image : « Fermer » revient en arrière dans l’historique', async () => {
    installed(true)
    await mount(<DocumentViewerHost />)
    const back = vi.spyOn(window.history, 'back').mockImplementation(() => window.dispatchEvent(new PopStateEvent('popstate')))
    await act(async () => openDocument({ url: '/api/attachments/4', filename: 'photo.jpg' }, true))
    expect(dialog()).not.toBeNull()
    await act(async () => {
      ;(dialog()!.querySelector('button[aria-label="Fermer"]') as HTMLButtonElement).click()
    })
    expect(back).toHaveBeenCalledTimes(1)
    expect(dialog()).toBeNull()
  })

  it('seule une adresse de l’API s’ouvre (panel sécurité)', async () => {
    const open = vi.spyOn(window, 'open').mockReturnValue(null)
    for (const url of ['https://ailleurs.example/x.pdf', '//ailleurs.example/x.pdf', 'javascript:alert(1)']) openDocument({ url, filename: 'x.pdf' }, false)
    expect(open).not.toHaveBeenCalled()
    installed(false)
    await mount(<DocumentLink url="javascript:alert(1)" filename="x.pdf">x</DocumentLink>)
    expect(box!.querySelector('a')!.hasAttribute('href')).toBe(false)
  })

  it('« Fermer » puis une autre image avant le retour : rien ne se rouvre, et sans retour l’aperçu se ferme quand même', async () => {
    installed(true)
    vi.useFakeTimers()
    await mount(<DocumentViewerHost />)
    const back = vi.spyOn(window.history, 'back').mockImplementation(() => undefined)
    const push = vi.spyOn(window.history, 'pushState')
    await act(async () => openDocument({ url: '/api/attachments/6', filename: 'a.png' }, true))
    await act(async () => {
      ;(dialog()!.querySelector('button[aria-label="Fermer"]') as HTMLButtonElement).click()
    })
    await act(async () => openDocument({ url: '/api/attachments/7', filename: 'b.png' }, true))
    expect(back).toHaveBeenCalledTimes(1)
    expect(push).toHaveBeenCalledTimes(1)
    await act(async () => {
      vi.advanceTimersByTime(1000)
    })
    expect(dialog()).toBeNull()
    vi.useRealTimers()
  })

  it('dans le navigateur, le lien garde son nouvel onglet', async () => {
    installed(false)
    await mount(
      <DocumentLink url="/api/attachments/5" filename="note.pdf">
        note.pdf
      </DocumentLink>,
    )
    const a = box!.querySelector('a')!
    expect(a.getAttribute('target')).toBe('_blank')
    const ev = new MouseEvent('click', { bubbles: true, cancelable: true })
    a.addEventListener('click', (e) => e.preventDefault()) // jsdom ne navigue pas
    a.dispatchEvent(ev)
    expect(dialog()).toBeNull()
  })
})

/** Garde : un document ne s'ouvre par `_blank` ou `window.open` que par `DocumentLink` et `openDocument`. */
describe('un seul chemin pour ouvrir un document', () => {
  const src = resolve(__dirname, '..')
  const files = (dir: string): string[] =>
    readdirSync(dir).flatMap((n) => {
      const p = join(dir, n)
      return statSync(p).isDirectory() ? files(p) : /\.tsx?$/.test(n) && !/\.test\./.test(n) ? [p] : []
    })
  // Liste fermée (panel front de la 0.8.5) : tout `_blank` ou `window.open` d'un autre fichier
  // échoue. Ici, des liens externes (dépôt de code, réunion en ligne, issues GitHub, essai, ANSSI,
  // documentation de l'API, site d'un éditeur, déclaration d'accessibilité) et des fenêtres préouvertes pour une impression.
  const EXTERNAL = new Set([
    'components/ProjectCodeCard.tsx',
    'components/DiscussButton.tsx',
    'components/RenderPane.tsx',
    'components/Shell.tsx',
    'domains/collaboration/FeedbackPage.tsx',
    'domains/organisation/CompliancePanel.tsx',
    'domains/organisation/MyApiCard.tsx',
    'domains/organisation/ProCard.tsx',
    'domains/platform/ConsoleSuivi.tsx',
    'domains/platform/HelpPage.tsx',
    'domains/platform/ConsoleSupervision.tsx',
    'domains/projects/ProjectSheetButton.tsx',
    // Stockage de l'entreprise (1.0.2) : un fichier s'ouvre chez la source, jamais par l'API
    'domains/projects/StoragePanel.tsx',
  ])

  it('aucun `_blank` ni `window.open` hors de la liste fermée', () => {
    const found: string[] = []
    for (const p of files(src)) {
      const rel = relative(src, p).replace(/\\/g, '/')
      if (rel === 'components/DocumentLink.tsx' || rel === 'lib/openDocument.ts' || rel.startsWith('console/') || EXTERNAL.has(rel)) continue
      const text = readFileSync(p, 'utf8')
      if (/target=["{'`]*_blank|window\.open\(/.test(text)) found.push(rel)
    }
    expect(found).toEqual([])
  })
})
