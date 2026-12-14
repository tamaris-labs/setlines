// Contrôle des crédits et marge calculée (0.5.0, lots 3 et 6), d'après la maquette validée le 27/11.
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import type { Budget, ProjectDetail } from '../api'
import { Available, OrderCredit, overrunOf } from '../domains/projects/BudgetCredits'
import { MarginDetail, MarginMode } from '../domains/projects/MarginDetail'

const line = { id: 'l1', section: 'investment' as const, fiscal_year: 2026, label: 'Licences', amount: 60_000, committed: 52_400, available: 7_600 }
const over = { ...line, id: 'l2', label: 'Migration', amount: 40_000, committed: 42_400, available: -2_400 }
const budget = (mode: Budget['credit_control']) => ({ credit_control: mode, lines: [line, over], labels: { investment: 'Investissement', operating: 'Fonctionnement', unassigned: '' } }) as unknown as Budget
const html = (node: React.ReactElement) => renderToStaticMarkup(node).replace(/ | /g, ' ')

describe('Disponible et dépassement (maquette, écrans 1 à 4)', () => {
  it('la ligne dit son disponible, ou de combien elle est dépassée', () => {
    expect(html(<Available l={line} />)).toContain('disponible 7 600,00 €')
    expect(html(<Available l={over} />)).toMatch(/dépassé de 2 400,00 €/)
    expect(html(<Available l={{ ...line, available: undefined }} />)).toBe('')
  })

  it('la commande qui dépasse : de combien, comme le serveur (dépassement de la ligne après la commande)', () => {
    expect(overrunOf(budget('warn'), 'l1', 20_000)).toBe(12_400)
    expect(overrunOf(budget('warn'), 'l1', 5_000)).toBe(0)
    expect(overrunOf(budget('warn'), 'l2', 1_000)).toBe(3_400)
    expect(overrunOf(budget('warn'), '', 1_000)).toBe(0)
  })

  it('« avertir » : enregistrée avec un message ; « bloquer » : refus ; « aucun » : rien', () => {
    const warn = html(<OrderCredit b={budget('warn')} lineId="l1" amount={20_000} id="m" />)
    expect(warn).toContain('role="status"')
    expect(warn).toContain('La commande dépasse de 12 400,00 € le disponible de la ligne.')
    expect(warn).toContain('Elle sera enregistrée.')
    const block = html(<OrderCredit b={budget('block')} lineId="l1" amount={20_000} id="m" />)
    expect(block).toContain('role="alert"')
    expect(block).toContain('Votre organisation bloque les dépassements')
    expect(html(<OrderCredit b={budget('off')} lineId="l1" amount={20_000} id="m" />)).toBe('')
    expect(html(<OrderCredit b={budget('warn')} lineId="" amount={3_000} id="m" />)).toContain('Sans ligne de budget, la commande n’est pas contrôlée.')
  })
})

describe('Marge calculée (maquette, écran 6)', () => {
  const p = {
    margin_mode: 'computed',
    revenue_actual: 180_000,
    budget_spent: 42_000,
    margin_time_cost: 96_000,
    unrated_days: 6,
    pending_days: 8,
    sold_days: 120,
    consumed_days: 104,
    access: { chooses_margin: true },
  } as unknown as ProjectDetail
  const save = () => {}

  it('le détail du calcul, les jours sans tarif et les jours vendus contre consommés', () => {
    const out = html(<MarginDetail p={p} edit={false} save={save} />)
    expect(out).toContain('− achats facturés')
    expect(out).toContain('42 000,00 €')
    expect(out).toContain('96 000,00 €')
    expect(out).toContain('sans tarif journalier ne sont pas comptés')
    expect(out).toContain('à valider ne sont pas encore comptés.')
    expect(out).toMatch(/consommés <b[^>]*>104<\/b> \(87 %\)/)
  })

  it('le mode se choisit par le responsable du projet seul', () => {
    expect(html(<MarginMode p={p} save={save} />)).toContain('aria-pressed="true"')
    expect(html(<MarginMode p={{ ...p, access: { chooses_margin: false } } as unknown as ProjectDetail} save={save} />)).toBe('')
  })

  it('en mode saisie, sans jours vendus : rien de plus qu’aujourd’hui', () => {
    expect(html(<MarginDetail p={{ ...p, margin_mode: 'entered', sold_days: null } as unknown as ProjectDetail} edit={false} save={save} />)).toBe('')
  })
})

describe('Ligne proposée à la commande (vérification de l’écran réel)', () => {
  it('une ligne déjà dépassée le dit, au lieu de « disponible 0,00 € »', async () => {
    const { lineOption } = await import('../domains/projects/BudgetCredits')
    expect(lineOption(budget('warn'), over).replace(/\u202f|\u00a0/g, ' ')).toContain('dépassée de 2 400,00 €')
    expect(lineOption(budget('off'), over)).not.toContain('dépassée')
  })
})
