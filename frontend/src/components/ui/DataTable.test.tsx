// @vitest-environment jsdom
// Tableau commun (0.7.2, lot 5 ; cahier 0.7, § 10) : en-têtes, nom de ligne, clavier, cartes au téléphone, vide.
import { act, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { DataTable, type Column } from './DataTable'
import { EmptyState } from './EmptyState'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

interface Row {
  id: string
  name: string
  owner: string
  budget: string
}

const ROWS: Row[] = [
  { id: 'a', name: 'Portail', owner: 'Claire', budget: '180 000 €' },
  { id: 'b', name: 'Messagerie', owner: 'Karim', budget: '64 000 €' },
]
const COLUMNS: Column<Row>[] = [
  { key: 'name', header: 'Projet', cell: (r) => r.name, primary: true },
  { key: 'owner', header: 'Responsable', cell: (r) => r.owner, secondary: true },
  { key: 'budget', header: 'Budget', cell: (r) => r.budget, align: 'end', width: 'narrow' },
]

const roots: (() => void)[] = []
afterEach(() => {
  roots.splice(0).forEach((f) => f())
  vi.unstubAllGlobals()
})

/** Taille d'écran simulée : `mobile` vrai sous 1 024 px */
function screen(mobile: boolean) {
  vi.stubGlobal('matchMedia', (query: string) => ({ matches: mobile, media: query, addEventListener: () => undefined, removeEventListener: () => undefined }))
}

async function show(node: ReactNode) {
  const box = document.createElement('div')
  document.body.appendChild(box)
  const root = createRoot(box)
  await act(async () => root.render(node))
  roots.push(() => {
    act(() => root.unmount())
    box.remove()
  })
  return box
}

const base = { caption: 'Projets', columns: COLUMNS, rows: ROWS, rowKey: (r: Row) => r.id, empty: 'Aucun projet.' }

describe('DataTable à l’ordinateur', () => {
  it('déclare ses en-têtes : colonnes en scope="col", la colonne primary en en-tête de ligne', async () => {
    screen(false)
    const el = await show(<DataTable {...base} />)
    const table = el.querySelector('table')!
    expect(table.querySelector('caption')!.textContent).toBe('Projets')
    expect([...table.querySelectorAll('thead th')].map((th) => [th.getAttribute('scope'), th.textContent])).toEqual([
      ['col', 'Projet'],
      ['col', 'Responsable'],
      ['col', 'Budget'],
    ])
    const rowHeads = [...table.querySelectorAll('tbody th')]
    expect(rowHeads.map((th) => [th.getAttribute('scope'), th.textContent])).toEqual([
      ['row', 'Portail'],
      ['row', 'Messagerie'],
    ])
    expect(table.querySelector('tbody td.sl-table-end')!.textContent).toBe('180 000 €')
    expect(table.querySelector('thead th.sl-table-narrow')).not.toBeNull()
  })

  it('défile dans une région nommée, atteignable au clavier', async () => {
    screen(false)
    const el = await show(<DataTable {...base} captionHidden />)
    const region = el.querySelector('[role="region"]')!
    expect(region.getAttribute('aria-label')).toBe('Projets')
    expect(region.getAttribute('tabindex')).toBe('0')
    expect(el.querySelector('caption')!.className).toBe('sr-only')
  })

  it('deux densités, par une classe locale, jamais par data-density (réservé à la racine)', async () => {
    screen(false)
    const el = await show(<DataTable {...base} density="compact" />)
    const table = el.querySelector('table')!
    expect(table.classList.contains('sl-table-compact')).toBe(true)
    expect(table.hasAttribute('data-density')).toBe(false)
  })

  it('ouvre une ligne par le bouton de son nom (clavier) ou par un clic sur la ligne', async () => {
    screen(false)
    const open = vi.fn()
    const el = await show(<DataTable {...base} onRowOpen={open} />)
    const button = el.querySelector('tbody th button')! as HTMLButtonElement
    expect(button.type).toBe('button')
    expect(button.textContent).toBe('Portail')
    await act(async () => button.click())
    expect(open).toHaveBeenLastCalledWith(ROWS[0])
    await act(async () => (el.querySelectorAll('tbody td')[3] as HTMLElement).click())
    expect(open).toHaveBeenLastCalledWith(ROWS[1])
    expect(open).toHaveBeenCalledTimes(2)
  })

  it('range les actions d’une ligne dans le menu « … » nommé d’après la ligne, sans ouvrir la ligne', async () => {
    screen(false)
    const open = vi.fn()
    const el = await show(<DataTable {...base} onRowOpen={open} rowActions={() => [{ label: 'Supprimer', onSelect: () => undefined, danger: true }]} />)
    const heads = [...el.querySelectorAll('thead th')]
    expect(heads.at(-1)!.textContent).toBe('Actions')
    const menu = el.querySelector('button[aria-label="Actions : Messagerie"]') as HTMLButtonElement
    expect(menu).not.toBeNull()
    await act(async () => menu.click())
    expect(open).not.toHaveBeenCalled()
  })

  it('n’a pas de menu quand aucune action n’est permise', async () => {
    screen(false)
    const el = await show(<DataTable {...base} rowActions={() => []} />)
    expect(el.querySelector('tbody button')).toBeNull()
  })
})

describe('DataTable au téléphone', () => {
  it('par défaut une ligne dense par objet, comme la liste des projets : titre, puis les valeurs, libellés lus seulement', async () => {
    screen(true)
    const el = await show(<DataTable {...base} rowActions={() => [{ label: 'Ouvrir', onSelect: () => undefined }]} />)
    expect(el.querySelector('table')).toBeNull()
    expect(el.querySelector('.sl-table-card, dl')).toBeNull()
    const list = el.querySelector('ul')!
    expect(list.getAttribute('aria-label')).toBe('Projets')
    const lines = list.querySelectorAll('li.sl-table-line')
    expect(lines).toHaveLength(2)
    expect(lines[0].querySelector('.sl-table-line-title')!.textContent).toBe('Portail')
    // Le montant se range à droite du titre, son libellé lu seulement
    const amount = lines[0].querySelector('.sl-table-end')!
    expect(amount.closest('.sl-table-line-values')!.previousElementSibling!.classList.contains('sl-table-line-title')).toBe(true)
    expect(amount.querySelector('.sr-only')!.textContent).toBe('Budget : ')
    expect(lines[0].querySelector('button[aria-label="Actions : Portail"]')).not.toBeNull()
    expect(el.textContent).not.toContain('Claire')
  })

  it('une carte par ligne quand l’écran le demande : titre de la colonne primary, paires libellé et valeur, sans les colonnes secondaires', async () => {
    screen(true)
    const el = await show(<DataTable {...base} phone="cards" rowActions={() => [{ label: 'Ouvrir', onSelect: () => undefined }]} />)
    expect(el.querySelector('table')).toBeNull()
    const list = el.querySelector('ul')!
    expect(list.getAttribute('aria-label')).toBe('Projets')
    const cards = list.querySelectorAll('li')
    expect(cards).toHaveLength(2)
    expect(cards[0].querySelector('.sl-table-card-title')!.textContent).toBe('Portail')
    expect([...cards[0].querySelectorAll('dt')].map((d) => d.textContent)).toEqual(['Budget'])
    expect(cards[0].querySelector('dd')!.classList.contains('sl-table-end')).toBe(true)
    expect(cards[0].querySelector('button[aria-label="Actions : Portail"]')).not.toBeNull()
    expect(el.textContent).not.toContain('Claire')
  })

  it('ou le tableau qui défile, jamais une table en display:block', async () => {
    screen(true)
    const el = await show(<DataTable {...base} phone="scroll" />)
    expect(el.querySelector('[role="region"] table')).not.toBeNull()
    expect([...el.querySelectorAll('thead th')].map((th) => th.textContent)).toEqual(['Projet', 'Budget'])
  })
})

describe('DataTable vide', () => {
  it('rend un texte en EmptyState de taille block, sans table', async () => {
    screen(false)
    const el = await show(<DataTable {...base} rows={[]} footer="Pied" />)
    expect(el.querySelector('table')).toBeNull()
    expect(el.querySelector('.sl-empty-block')!.textContent).toBe('Aucun projet.')
    expect(el.textContent).toContain('Projets')
    expect(el.textContent).toContain('Pied')
  })

  it('garde l’EmptyState donné, avec son action', async () => {
    screen(true)
    const el = await show(
      <DataTable
        {...base}
        rows={[]}
        captionHidden
        empty={
          <EmptyState size="block" action={<a href="#/x">Effacer les filtres</a>}>
            Aucun projet ne correspond.
          </EmptyState>
        }
      />,
    )
    expect(el.querySelectorAll('.sl-empty-block')).toHaveLength(1)
    expect(el.querySelector('.sl-empty-block a')!.textContent).toBe('Effacer les filtres')
    expect(el.textContent).not.toContain('Projets')
  })
})
