import { describe, expect, it } from 'vitest'

import { assigneeOptions } from './assignees'

const julie = { id: 'j', name: 'Julie Bernard' }
const aurelie = { id: 'a', name: 'Aurélie Martin' }
const thomas = { id: 't', name: 'Thomas Roux' }

describe('responsables proposés par le tableur (audit 0.1.10, A2)', () => {
  it("propose l'équipe du projet, pas seulement les personnes déjà affectées", () => {
    const crew = [{ user: julie }, { user: thomas }, { user: null }, { user: julie }]
    expect(assigneeOptions(crew, {}, null, aurelie)).toEqual([julie, thomas, aurelie])
  })

  it("ajoute les membres de l'équipe à qui la tâche est confiée, quand on la dirige", () => {
    expect(assigneeOptions([], { team1: [aurelie, thomas] }, 'team1', null)).toEqual([aurelie, thomas])
    expect(assigneeOptions([], { team1: [aurelie] }, 'team2', null)).toEqual([])
  })

  it('qui modifie le projet confie à tout membre de ses équipes (audit 0.1.18, P3)', () => {
    expect(assigneeOptions([{ user: julie }], { team1: [aurelie], team2: [thomas] }, 'team1', null)).toEqual([julie, aurelie, thomas])
  })

  it('garde la personne affectée même hors de ces listes', () => {
    expect(assigneeOptions([{ user: julie }], {}, null, { id: 'x', name: 'Ancienne' })).toEqual([julie, { id: 'x', name: 'Ancienne' }])
  })
})
