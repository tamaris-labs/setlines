// @vitest-environment jsdom
import { act } from 'react'
import { afterEach, describe, expect, it } from 'vitest'

import { renderScreen, stubApi, stubBrowser, type Rendered } from '../../test/renderScreen'
import { CompliancePanel } from './CompliancePanel'

// Paramétrage › Conformité au téléphone (retour du propriétaire du 07/12, « A », 0.9.3) : les types
// visés d'une check-list ne s'étalent plus sous son nom, ils se rangent dans un pli « Types visés (n) »,
// fermé hors modification, ouvert dans l'éditeur.
const types = ['Travaux électriques', 'Voirie', 'Bâtiment', 'Éclairage public', 'Réseaux'].map((name, i) => ({ id: `t${i}`, name, digital: false }))
const settings = {
  enabled: true,
  nis2_status: 'none',
  sector: 'public',
  types,
  people: [],
  standards: [],
  templates: [
    { id: 'c1', name: 'Sécurité des chantiers', standard: null, gate: 'launch', mode: 'warn', scope: 'types', type_ids: ['t0', 't1', 't2'], active: true, items: [{ label: 'Plan de prévention', required: true, needs_document: false }] },
  ],
}

let shown: Rendered | null = null
afterEach(() => {
  shown?.unmount()
  shown = null
})

describe('types visés d’une check-list', () => {
  it('se rangent dans un pli « Types visés (n) » fermé', async () => {
    stubBrowser(true)
    stubApi({ '/admin/compliance': settings })
    shown = await renderScreen(<CompliancePanel />)
    const fold = [...shown.container.querySelectorAll('details')].find((d) => d.querySelector('summary')?.textContent === 'Types visés (3)')
    expect(fold).toBeDefined()
    expect(fold?.open).toBe(false)
    expect(fold?.textContent).toContain('Voirie')
    // Plus de liste des noms dans la ligne de résumé
    expect(shown.container.textContent).not.toContain('types : Travaux électriques')
    // Un seul point : « 1 point », pas « 1 points » (vérification des profils de la 0.9.3)
    expect(shown.container.textContent).toContain('1 point ·')
  })

  it('le compte du pli est celui des noms montrés (relecture de la 0.9.3)', async () => {
    stubBrowser(true)
    const stale = { ...settings, templates: [{ ...settings.templates[0], type_ids: ['t0', 't1', 'disparu'] }] }
    stubApi({ '/admin/compliance': stale })
    shown = await renderScreen(<CompliancePanel />)
    const summaries = [...shown.container.querySelectorAll('summary')].map((x) => x.textContent)
    expect(summaries).toContain('Types visés (2)')
  })

  it('le pli est ouvert dans l’éditeur de la check-list', async () => {
    stubBrowser(true)
    stubApi({ '/admin/compliance': settings })
    shown = await renderScreen(<CompliancePanel />)
    const edit = shown.container.querySelector<HTMLButtonElement>('button[aria-label="Modifier « Sécurité des chantiers »"]')
    await act(async () => edit?.click())
    const fold = [...shown.container.querySelectorAll('details')].find((d) => d.querySelector('summary')?.textContent === 'Types visés (3)')
    expect(fold?.open).toBe(true)
    expect(fold?.querySelectorAll('input[type="checkbox"]')).toHaveLength(5)
  })
})
