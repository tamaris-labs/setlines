import { describe, expect, it } from 'vitest'

import { menuSections, splitActions } from './pageActions'
import { boardActions, meetingActions, requestActions } from './screenActions'

const keys = (xs: { key: string }[]) => xs.map((x) => x.key)

describe('séance : action principale selon l’étape', () => {
  it('prévue : tenir ; valider dans le menu, avant les exports', () => {
    const p = meetingActions({ status: 'planned', canEdit: true, isMember: true, pptx: true })
    expect(p.primary?.label).toBe('Tenir la séance')
    expect(p.primary?.short).toBe('Tenir')
    expect(keys(p.menu)).toEqual(['close', 'ics', 'pdf', 'pptx'])
    expect(menuSections(p.menu.map((a) => ({ label: a.label, group: a.group }))).map((s) => s.length)).toEqual([1, 3])
  })
  it('tenue : valider le compte rendu', () => {
    const p = meetingActions({ status: 'held', canEdit: true, isMember: true, pptx: true })
    expect(p.primary?.key).toBe('close')
    expect(keys(p.menu)).toEqual(['ics', 'pdf', 'pptx'])
  })
  it('validée, ou sans droit d’édition : pas d’action principale, les exports seulement', () => {
    expect(meetingActions({ status: 'closed', canEdit: true, isMember: true }).primary).toBeNull()
    const ro = meetingActions({ status: 'planned', canEdit: false, isMember: false })
    expect(ro.primary).toBeNull()
    expect(keys(ro.menu)).toEqual(['ics'])
  })
})

describe('demande : action principale selon l’état', () => {
  const base = { projectId: null, canInstruct: true, canCreateProject: false, canSimulate: true }
  it('à arbitrer : « Accepter… » en tête ; attente, refus, instruction, puis la simulation', () => {
    const p = requestActions({ ...base, status: 'arbitration' })
    expect(p.primary?.label).toBe('Accepter…')
    expect(p.menu.map((a) => a.label)).toEqual(['Mettre en attente', 'Refuser', 'Mettre en instruction', 'Simuler dans Arbitrage'])
    expect(p.menu.at(-1)?.group).toBe('setting')
  })
  it('en instruction et estimée : présenter à l’arbitrage avant d’accepter (DSI M1)', () => {
    const p = requestActions({ ...base, status: 'review', readyForArbitration: true })
    expect(p.primary?.key).toBe('arbitration')
    expect(keys(p.menu)).toContain('accepted')
    expect(requestActions({ ...base, status: 'review' }).primary?.key).toBe('accepted')
  })
  it('acceptée : « Créer le projet » pour qui le peut', () => {
    const p = requestActions({ ...base, status: 'accepted', canCreateProject: true })
    expect(p.primary?.key).toBe('create')
    expect(keys(p.menu)).toEqual(['review', 'simulate'])
    expect(requestActions({ ...base, status: 'accepted' }).primary).toBeNull()
  })
  it('déposée : mettre en instruction', () => {
    const p = requestActions({ ...base, status: 'submitted', canSimulate: false })
    expect(p.primary?.key).toBe('review')
    expect(keys(p.menu)).toEqual(['rejected'])
  })
  it('devenue projet, ou lecteur : aucune décision', () => {
    const done = requestActions({ ...base, status: 'accepted', projectId: 'p', canCreateProject: true })
    expect(done.primary).toBeNull()
    expect(keys(done.menu)).toEqual(['simulate'])
    expect(requestActions({ ...base, status: 'arbitration', canInstruct: false })).toEqual({ primary: null, menu: [] })
  })

  it('une demande à compléter ne propose ni instruction, ni arbitrage, ni acceptation (P2, 0.6.5)', () => {
    const p = requestActions({ ...base, status: 'submitted', incomplete: true })
    const all = [p.primary?.key, ...keys(p.menu)]
    for (const k of ['review', 'arbitration', 'accepted']) expect(all).not.toContain(k)
    expect(all).toContain('rejected')
  })
})

describe('Kanban', () => {
  it('« Tirer » jamais dans la barre, même au téléphone ; colonnes pour qui modifie', () => {
    expect(boardActions({ canEdit: true, canPull: true, mobile: true }).primary).toBeNull()
    expect(boardActions({ canEdit: true, canPull: true, mobile: false }).primary).toBeNull()
    expect(keys(boardActions({ canEdit: true, canPull: true, mobile: false }).menu)).toEqual(['columns'])
    expect(boardActions({ canEdit: false, canPull: true, mobile: true }).menu).toEqual([])
  })
})

describe('ordre du menu', () => {
  it('décisions, réglages, exports, quel que soit l’ordre donné', () => {
    const { sections, hidden } = splitActions(
      [
        { label: 'Exporter (CSV)', group: 'export' },
        { label: 'Colonnes…', group: 'setting' },
        { label: 'Refuser' },
        { label: 'Mettre en attente', group: 'decision' },
      ],
      0,
      false,
    )
    expect(sections.map((s) => s.map((a) => a.label))).toEqual([['Refuser', 'Mettre en attente'], ['Colonnes…'], ['Exporter (CSV)']])
    expect(hidden.map((a) => a.label)).toEqual(['Refuser', 'Mettre en attente', 'Colonnes…', 'Exporter (CSV)'])
  })
})

describe('export PowerPoint (version Pro, 0.6.0)', () => {
  it('ne propose pas le PowerPoint sans la version Pro', () => {
    const p = meetingActions({ status: 'closed', canEdit: true, isMember: true })
    expect(p.menu.map((a) => a.key)).toEqual(['ics', 'pdf'])
  })
})
