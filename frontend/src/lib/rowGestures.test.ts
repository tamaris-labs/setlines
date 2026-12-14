import { describe, expect, it, vi } from 'vitest'

import type { WorkItem } from '../api'
import { deferredRead, performReport, performWork, reportDates, workGestures } from './rowGestures'
import { createSwipeController } from './swipe'

const base: WorkItem = { kind: 'task', id: 't1', title: 'Câblage', project_id: 'p1', project: 'Écoles', due: '2026-11-04', start: null, progress: 40, status: null, late: false, via: 'vous', can_update: true, link: '#' }
const action: WorkItem = { ...base, kind: 'action', id: 'a1', progress: null }

const fakeApi = () => ({ patchAction: vi.fn(() => Promise.resolve({})), setProgress: vi.fn(() => Promise.resolve({})) })

describe('gestes permis', () => {
  it('action : Fait ; Reporter seulement pour qui peut changer l’échéance', () => {
    expect(workGestures(action, true)).toEqual({ right: 'done', left: 'report' })
    expect(workGestures(action, false)).toEqual({ right: 'done', left: null })
  })
  it('tâche : 100 % si l’on peut donner l’avancement et qu’elle n’y est pas déjà', () => {
    expect(workGestures(base, true)).toEqual({ right: 'complete', left: null })
    expect(workGestures({ ...base, can_update: false }, true)).toEqual({ right: null, left: null })
    expect(workGestures({ ...base, progress: 100 }, true).right).toBeNull()
  })
  it('story et sous-tâche : aucun geste', () => {
    expect(workGestures({ ...base, kind: 'story' }, true)).toEqual({ right: null, left: null })
  })
})

describe('Reporter : dates proposées', () => {
  it('un vendredi : demain samedi, lundi suivant', () => {
    expect(reportDates('2026-10-30')).toEqual({ tomorrow: '2026-10-31', monday: '2026-11-02' })
  })
  it('un dimanche : demain est lundi, « lundi prochain » est celui d’après', () => {
    expect(reportDates('2026-11-01')).toEqual({ tomorrow: '2026-11-02', monday: '2026-11-09' })
  })
})

describe('geste puis Annuler : mêmes appels que les boutons', () => {
  it('Fait sur une action, puis Annuler la rouvre', async () => {
    const api = fakeApi()
    const undo = await performWork(api, action, 'done')
    expect(api.patchAction).toHaveBeenCalledWith('a1', { done: true })
    await undo()
    expect(api.patchAction).toHaveBeenLastCalledWith('a1', { done: false })
  })
  it('100 % sur une tâche, puis Annuler rend l’avancement d’avant', async () => {
    const api = fakeApi()
    const undo = await performWork(api, base, 'complete')
    expect(api.setProgress).toHaveBeenCalledWith('p1', 't1', 100)
    await undo()
    expect(api.setProgress).toHaveBeenLastCalledWith('p1', 't1', 40)
  })
  it('Reporter, puis Annuler rend l’échéance d’avant (même vide)', async () => {
    const api = fakeApi()
    const undo = await performReport(api, { ...action, due: null }, '2026-11-02')
    expect(api.patchAction).toHaveBeenCalledWith('a1', { due_date: '2026-11-02' })
    await undo()
    expect(api.patchAction).toHaveBeenLastCalledWith('a1', { due_date: null })
  })
  it('un échec de l’appel ne rend pas d’annulation', async () => {
    const api = { ...fakeApi(), patchAction: vi.fn(() => Promise.reject(new Error('refusé'))) }
    await expect(performWork(api, action, 'done')).rejects.toThrow('refusé')
  })
})

describe('ligne balayée de bout en bout', () => {
  it('balayer à droite → Fait ; mouvement vertical → aucun appel', async () => {
    const api = fakeApi()
    const ctl = createSwipeController({
      allowed: () => ({ left: false, right: true }),
      onOffset: () => undefined,
      onCommit: (dir) => dir === 'right' && void performWork(api, action, 'done'),
    })
    ctl.down(200, 300, 0, 400)
    for (let y = 320; y < 700; y += 40) ctl.move(205, y, y)
    ctl.up(205, 800)
    expect(api.patchAction).not.toHaveBeenCalled()
    ctl.down(100, 300, 0, 400)
    for (let x = 120; x <= 320; x += 20) ctl.move(x, 300, x * 4)
    ctl.up(320, 1400)
    expect(api.patchAction).toHaveBeenCalledWith('a1', { done: true })
  })
})

describe('Marquer lu par balayage : écriture différée', () => {
  const timers = () => {
    let pending: (() => void) | null = null
    return {
      schedule: (fn: () => void) => ((pending = fn), 1),
      cancel: () => (pending = null),
      fire: () => pending?.(),
    }
  }
  it('sans Annuler : la notification est marquée lue à la fin du délai', () => {
    const t = timers()
    const commit = vi.fn()
    deferredRead('n1', { commit, schedule: t.schedule, cancel: t.cancel })
    expect(commit).not.toHaveBeenCalled()
    t.fire()
    expect(commit).toHaveBeenCalledWith(['n1'])
  })
  it('Annuler avant la fin : aucun appel', () => {
    const t = timers()
    const commit = vi.fn()
    const r = deferredRead('n1', { commit, schedule: t.schedule, cancel: t.cancel })
    expect(r.undo()).toBe(true)
    t.fire()
    expect(commit).not.toHaveBeenCalled()
  })
  it('Annuler après l’écriture ne fait rien', () => {
    const t = timers()
    const commit = vi.fn()
    const r = deferredRead('n1', { commit, schedule: t.schedule, cancel: t.cancel })
    t.fire()
    expect(r.undo()).toBe(false)
    expect(commit).toHaveBeenCalledTimes(1)
  })
})
