// Budget importé et pluriannuel (0.5.1), d'après la maquette validée le 28/11 (vues 1, 5, 6, 7 et 8).
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, describe, expect, it } from 'vitest'

import type { Authorisation, Budget, PeakExtra, PeakView } from '../api'
import { PeakBudget } from '../domains/arbitrage/PeakBudget'
import { ApCp, apAction, apTab, opensAp, showsAp } from '../domains/projects/BudgetAp'
import { importActions } from '../domains/projects/BudgetImport'
import { menuSections } from '../lib/pageActions'
import { setSectorForTests } from '../lib/i18n'

const html = (node: React.ReactElement) =>
  renderToStaticMarkup(<QueryClientProvider client={new QueryClient()}>{node}</QueryClientProvider>).replace(/[  ]/g, ' ')

const ap: Authorisation = {
  id: 'a1',
  reference: 'AP-2026-07',
  amount: 1_200_000,
  voted_on: '2026-02-12',
  updated_by: 'Claire Martin',
  credits: [
    { fiscal_year: 2026, voted: 400_000, carried_in: 0, carried_out: 40_000, amount: 360_000, committed: 402_000, spent: 330_000, paid: 312_400, remaining: 47_600, carry_room: 47_600, over: 42_000 },
    { fiscal_year: 2027, voted: 480_000, carried_in: 40_000, carried_out: 0, amount: 520_000, committed: 96_000, spent: 0, paid: 0, remaining: 520_000, carry_room: 520_000, over: 0 },
    { fiscal_year: 2028, voted: 320_000, carried_in: 0, carried_out: 0, amount: 320_000, committed: 0, spent: 0, paid: 0, remaining: 320_000, carry_room: 320_000, over: 0 },
  ],
  credits_total: 1_200_000,
  unscheduled: 0,
  committed: 498_000,
  spent: 330_000,
  paid: 312_400,
  remaining: 887_600,
  over_ap: 0,
  carryovers: [{ id: 'c1', from_year: 2026, to_year: 2027, amount: 40_000, reason: 'Retard de livraison des mâts', created_by: 'Claire Martin', created_at: '2026-11-20T10:00:00' }],
  coverage: { covered: 3, confidential: 1, unread: 0, own: [{ id: 'o1', name: 'Caméras du centre', reference: 'AP-2025-11' }], own_hidden: 0 },
}
const budget = (patch: Partial<Budget> = {}) =>
  ({ project_id: 'p', sector: 'public', unit: 'TTC', can_edit: true, authorisation: ap, can_manage_ap: true, lines: [], orders: [], ...patch }) as unknown as Budget
const noop = () => {}

afterEach(() => setSectorForTests('public'))

describe('AP du programme et ses reports (vues 5 et 6)', () => {
  it('l’échéancier dit les reports, le dépassement du CP et la couverture', () => {
    const out = html(<ApCp b={budget()} projectId="p" onChange={noop} programme />)
    expect(out).toContain('AP-2026-07')
    expect(out).toContain('Reste sur l’AP')
    expect(out).toContain('400 000,00 € votés, dont 40 000,00 € reportés en 2027')
    expect(out).toContain('dont 40 000,00 € reportés de 2026')
    expect(out).toContain('En 2026, l’engagé (402 000,00 €) dépasse le CP de l’exercice (360 000,00 €).')
    expect(out).toContain('Couvre 3 opérations, dont une confidentielle comptée sans nom.')
    expect(out).toContain('Caméras du centre (AP-2025-11)')
    expect(out).toContain('Annuler le report')
    expect(out).toContain('commandes et factures d’investissement des opérations couvertes')
  })

  it('« Reporter » sur chaque exercice qui a un suivant, jamais sur le dernier', () => {
    const out = html(<ApCp b={budget()} projectId="p" onChange={noop} programme />)
    expect(out).toContain('aria-label="Reporter des crédits de 2026"')
    expect(out).toContain('aria-label="Reporter des crédits de 2027"')
    expect(out).not.toContain('aria-label="Reporter des crédits de 2028"')
  })

  it('en lecture (direction, DGS, élus) : ni « Reporter », ni « Réviser », ni « Annuler le report »', () => {
    const out = html(<ApCp b={budget({ can_manage_ap: false })} projectId="p" onChange={noop} programme />)
    expect(out).toContain('AP-2026-07')
    expect(out).not.toContain('Reporter des crédits')
    expect(out).not.toContain('Réviser')
    expect(out).not.toContain('Annuler le report')
  })
})

describe('Enveloppe pluriannuelle d’un programme, dans le privé (vue 7)', () => {
  it('le même écran, avec le vocabulaire de l’entreprise', () => {
    setSectorForTests('private')
    const out = html(<ApCp b={budget({ sector: 'private', unit: 'HT', authorisation: { ...ap, reference: 'ENV-ERP-2026', coverage: null } })} projectId="p" onChange={noop} programme />)
    expect(out).toContain('ENV-ERP-2026, enveloppe CAPEX')
    expect(out).toContain('Tranche restante')
    expect(out).toContain('Payé')
    expect(out).toContain('Réviser l’enveloppe')
    expect(out).not.toContain('CP restants')
  })

  it('sans enveloppe : « Ouvrir une enveloppe pluriannuelle » à qui la gère', () => {
    const out = html(<ApCp b={budget({ sector: 'private', authorisation: null })} projectId="p" onChange={noop} programme />)
    expect(out).toContain('Aucune enveloppe pluriannuelle.')
    expect(out).toContain('Ouvrir une enveloppe pluriannuelle')
  })
})

describe('Taille Équipe, options coupées : rien de nouveau', () => {
  it('ni AP, ni import, sans autorisation et sans droit', () => {
    expect(showsAp(budget({ authorisation: null, can_manage_ap: false }))).toBe(false)
    expect(showsAp(undefined)).toBe(false)
  })
})

describe('Menu « … » de l’onglet Budget (vue 1)', () => {
  it('les deux entrées d’import viennent après les exports, séparées par un filet', () => {
    const exports = [{ label: 'Exporter le budget (Excel)', group: 'export' as const }]
    const sections = menuSections([...importActions('p', 'Vidéoprotection', noop), ...exports])
    expect(sections.map((s) => s.map((a) => a.label))).toEqual([
      ['Exporter le budget (Excel)'],
      ['Télécharger le modèle d’import (Excel)', 'Importer un fichier (budget, commandes, factures)…'],
    ])
  })
})

describe('Budget d’une demande simulée dans l’Arbitrage (vue 8)', () => {
  const view = { budget: [{ year: '2026', baseline: 1_240_000, scenario: 1_296_000, extras: 31_000 }] } as unknown as PeakView
  const extra: PeakExtra = { key: 'D-12', name: 'Portail famille', team_id: 't', days_per_month: 20, months: 6, rank: 1, budget: 95_000 }

  it('la colonne « dont demandes simulées » paraît avec une demande au scénario', () => {
    const out = html(<PeakBudget current={view} now={[{ year: '2026', baseline: 1_240_000, scenario: 1_250_000 }]} open extras={[extra]} onBudget={noop} />)
    expect(out).toContain('dont demandes simulées')
    expect(out).toContain('31 k€')
    expect(out).toContain('aria-label="Budget estimé de Portail famille"')
  })

  it('sans montant, la demande pèse sur la charge seule ; sans demande, pas de colonne', () => {
    const out = html(<PeakBudget current={view} now={undefined} open extras={[{ ...extra, budget: null }]} onBudget={noop} />)
    expect(out).toContain('Portail famille n’a pas de budget estimé : elle pèse sur la charge seule.')
    expect(html(<PeakBudget current={view} now={undefined} open extras={[]} onBudget={noop} />)).not.toContain('dont demandes simulées')
  })

  it('qui ne voit pas les montants ne voit ni la colonne ni le champ', () => {
    const out = html(<PeakBudget current={{ budget: null } as unknown as PeakView} now={undefined} open extras={[extra]} onBudget={noop} />)
    expect(out).not.toContain('dont demandes simulées')
    expect(out).not.toContain('Budget estimé de')
  })
})

describe('P8 (0.6.5) : l’onglet AP/CP seulement si une autorisation existe', () => {
  it('sans AP, pas d’onglet ; qui la gère l’ouvre depuis le menu d’actions', () => {
    const none = budget({ authorisation: null, can_manage_ap: true })
    expect(showsAp(none)).toBe(false)
    expect(opensAp(none)).toBe(true)
    expect(apAction(none)).toBe('Saisir l’AP et ses CP')
    expect(apAction(budget({ authorisation: null, sector: 'private' }))).toBe('Ouvrir une enveloppe pluriannuelle')
    expect(opensAp(budget({ authorisation: null, can_manage_ap: false }))).toBe(false)
  })
  it('avec une AP : l’onglet, nommé selon le secteur, et plus d’entrée de menu', () => {
    const some = budget({})
    expect(showsAp(some)).toBe(true)
    expect(opensAp(some)).toBe(false)
    expect(apTab(some)).toBe('AP/CP')
    expect(apTab(budget({ sector: 'private' }))).toBe('Enveloppe')
  })
  it('ouverte depuis le menu : le formulaire d’emblée', () => {
    const out = html(<ApCp b={budget({ authorisation: null })} projectId="p" onChange={noop} creating />)
    expect(out).not.toContain('Aucune autorisation de programme')
  })
})
