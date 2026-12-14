// Bloc Conformité de la synthèse replié par défaut (#496, retour du 30/11) : l'en-tête et l'état
// restent visibles, le détail des check-lists s'ouvre à la demande ou depuis la fenêtre de lancement.
// @vitest-environment jsdom
import { act } from 'react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import type { ProjectCompliance } from '../../api'
import { renderScreen, stubApi, stubBrowser, type Rendered } from '../../test/renderScreen'
import { COMPLIANCE_OPEN_EVENT } from '../../components/LaunchDialog'
import { canReadCompliance } from '../../lib/complianceAccess'
import { ComplianceBlock } from './ComplianceBlock'

const compliance: ProjectCompliance = {
  enabled: true,
  can_check: true,
  health: 'missing',
  missing_required: 2,
  documents: [],
  checklists: [
    {
      template_id: 't1',
      name: 'AIPD',
      gate: 'launch',
      mode: 'warn',
      done: 0,
      total: 2,
      missing_required: 2,
      summary: '0/2',
      points: ['Traitements recensés', 'Nécessité évaluée'].map((label, i) => ({
        item_id: `i${i}`,
        label,
        help: null,
        required: true,
        needs_document: false,
        state: 'todo' as const,
        reason: null,
        document: null,
        author: null,
        updated_at: null,
      })),
    },
  ],
}

let view: Rendered
const mount = async () => {
  stubBrowser()
  stubApi({ '/projects/p1/compliance': compliance })
  view = await renderScreen(<ComplianceBlock projectId="p1" />)
  return view.container
}

beforeEach(() => {
  document.body.innerHTML = ''
})
afterEach(() => view?.unmount())

describe('bloc Conformité de la synthèse (#496)', () => {
  it('replié par défaut : le titre et l’état, pas le détail des points', async () => {
    const c = await mount()
    expect(c.textContent).toContain('Conformité')
    expect(c.textContent).toContain('2 obligatoires manquants')
    expect(c.textContent).not.toContain('Traitements recensés')
    expect(c.querySelector('button[aria-expanded="false"]')).not.toBeNull()
  })

  it('un clic sur l’en-tête déplie le détail, un second le replie', async () => {
    const c = await mount()
    const toggle = () => c.querySelector<HTMLButtonElement>('button[aria-expanded]')!
    await act(async () => toggle().click())
    expect(c.textContent).toContain('Traitements recensés')
    expect(toggle().getAttribute('aria-expanded')).toBe('true')
    await act(async () => toggle().click())
    expect(c.textContent).not.toContain('Traitements recensés')
  })

  it('la fenêtre de lancement peut l’ouvrir avant de s’y rendre', async () => {
    const c = await mount()
    await act(async () => {
      window.dispatchEvent(new Event(COMPLIANCE_OPEN_EVENT))
    })
    expect(c.textContent).toContain('Traitements recensés')
  })
})

describe('rouge réservé au blocage (0.7.4)', () => {
  const withList = (gate: 'launch' | 'closeout', health: ProjectCompliance['health']): ProjectCompliance => ({
    ...compliance,
    health,
    checklists: [{ ...compliance.checklists[0], gate, mode: 'block' }],
  })
  const open = async (c: ProjectCompliance, status?: 'draft' | 'active') => {
    stubBrowser()
    stubApi({ '/projects/p1/compliance': c })
    view = await renderScreen(<ComplianceBlock projectId="p1" status={status} />)
    await act(async () => view.container.querySelector<HTMLButtonElement>('button[aria-expanded]')!.click())
    return view.container
  }

  it('check-list bloquante d’une porte déjà passée : ni rouge ni « bloque le passage »', async () => {
    const c = await open(withList('launch', 'missing'), 'active')
    expect(c.textContent).not.toContain('bloque le passage')
    expect(c.innerHTML).not.toContain('text-danger')
  })

  it('check-list bloquante de la porte suivante : rouge et « bloque le passage »', async () => {
    const c = await open(withList('closeout', 'blocked'), 'active')
    expect(c.textContent).toContain('bloque le passage')
    expect(c.querySelector('.text-danger')).not.toBeNull()
  })

  it('sans statut connu, l’état du serveur décide', async () => {
    const c = await open(withList('launch', 'missing'))
    expect(c.textContent).not.toContain('bloque le passage')
  })
})

describe('qui demande la conformité d’un projet', () => {
  const open = { masked: false, access: { vendor_view: false } }
  it('un membre qui lit le projet en entier', () => {
    expect(canReadCompliance(open, false, true)).toBe(true)
  })
  it('ni un externe, ni un projet masqué, ni un prestataire, ni le module fermé (le serveur répondrait 404)', () => {
    expect(canReadCompliance(open, false, false)).toBe(false)
    expect(canReadCompliance({ ...open, masked: true }, false, true)).toBe(false)
    expect(canReadCompliance({ ...open, access: { vendor_view: true } }, false, true)).toBe(false)
    expect(canReadCompliance(open, true, true)).toBe(false)
  })
})
