import { describe, expect, it, vi } from 'vitest'

import { COMMIT_RATIO, EDGE_GUARD, createSwipeController, endSwipe, isArmed, moveSwipe, startSwipe } from './swipe'

const both = { left: true, right: true }
const W = 400

/** Glisse de (x0, y) à x1 en `steps` échantillons répartis sur `ms` millisecondes. */
function drag(x0: number, x1: number, ms: number, opts: { y?: number; dy?: number; allowed?: { left: boolean; right: boolean } } = {}) {
  const y = opts.y ?? 300
  let s = startSwipe(x0, y, 0, W, opts.allowed ?? both)
  const steps = 10
  for (let i = 1; i <= steps; i++) s = moveSwipe(s, x0 + ((x1 - x0) * i) / steps, y + ((opts.dy ?? 0) * i) / steps, (ms * i) / steps)
  return { s, dir: endSwipe(s, x1, ms) }
}

describe('balayage : seuils et sens', () => {
  it('valide vers la droite au-delà de 35 % de la largeur, même lentement', () => {
    expect(drag(100, 100 + COMMIT_RATIO * W + 2, 2000).dir).toBe('right')
  })
  it('valide vers la gauche', () => {
    expect(drag(350, 350 - 160, 2000).dir).toBe('left')
  })
  it('ne valide pas un petit glissement lent', () => {
    expect(drag(100, 160, 1000).dir).toBeNull()
  })
  it('valide un lancer net, court mais rapide', () => {
    expect(drag(100, 170, 60).dir).toBe('right')
  })
  it('un lancer trop court ne compte pas', () => {
    expect(drag(100, 130, 20).dir).toBeNull()
  })
  it('signale le seuil passé pendant le geste', () => {
    expect(isArmed(drag(100, 100 + COMMIT_RATIO * W + 2, 2000).s)).toBe(true)
    expect(isArmed(drag(100, 150, 2000).s)).toBe(false)
  })
})

describe('balayage : ce qui l’emporte', () => {
  it('le défilement vertical l’emporte si le mouvement est d’abord vertical', () => {
    const { s, dir } = drag(100, 300, 2000, { dy: 400 })
    expect(s.axis).toBe('vertical')
    expect(s.offset).toBe(0)
    expect(dir).toBeNull()
  })
  it('une fois vertical, la ligne ne bouge plus même si le doigt part ensuite de côté', () => {
    let s = startSwipe(100, 300, 0, W, both)
    s = moveSwipe(s, 102, 330, 50)
    s = moveSwipe(s, 380, 335, 100)
    expect(s.axis).toBe('vertical')
    expect(endSwipe(s, 380, 120)).toBeNull()
  })
  it('rien ne démarre depuis le bord gauche de l’écran (retour d’iOS)', () => {
    const { s, dir } = drag(EDGE_GUARD - 4, 300, 2000)
    expect(s.axis).toBe('ignored')
    expect(dir).toBeNull()
  })
  it('un sens sans action ne bouge pas la ligne', () => {
    const { s, dir } = drag(100, 300, 2000, { allowed: { left: true, right: false } })
    expect(s.offset).toBe(0)
    expect(dir).toBeNull()
  })
  it('aucune action : geste ignoré', () => {
    expect(startSwipe(100, 300, 0, W, { left: false, right: false }).axis).toBe('ignored')
  })
})

describe('pilote de ligne', () => {
  const make = () => {
    const onCommit = vi.fn()
    const onOffset = vi.fn()
    const ctl = createSwipeController({ allowed: () => both, onOffset, onCommit })
    return { ctl, onCommit, onOffset }
  }
  it('geste horizontal franc : un seul appel, ligne remise en place, clic suivant ignoré', () => {
    const { ctl, onCommit, onOffset } = make()
    ctl.down(100, 300, 0, W)
    for (let x = 120; x <= 300; x += 20) ctl.move(x, 302, x * 5)
    ctl.up(300, 1600)
    expect(onCommit).toHaveBeenCalledTimes(1)
    expect(onCommit).toHaveBeenCalledWith('right')
    expect(onOffset).toHaveBeenLastCalledWith(0, false)
    expect(ctl.dragged(1650)).toBe(true)
    // Le clic suivant (au clavier par exemple) n'est plus bloqué
    expect(ctl.dragged(1700)).toBe(false)
  })
  it('un clic bien après le geste (clavier) n’est pas bloqué', () => {
    const { ctl } = make()
    ctl.down(100, 300, 0, W)
    for (let x = 120; x <= 300; x += 20) ctl.move(x, 302, x * 5)
    ctl.up(300, 1600)
    expect(ctl.dragged(5000)).toBe(false)
  })
  it('mouvement vertical : rien, et le clic reste un clic', () => {
    const { ctl, onCommit } = make()
    ctl.down(100, 300, 0, W)
    for (let y = 320; y <= 600; y += 20) ctl.move(110, y, y)
    ctl.up(110, 700)
    expect(onCommit).not.toHaveBeenCalled()
    expect(ctl.dragged()).toBe(false)
  })
  it('simple appui : pas de geste, le clic ouvre la ligne', () => {
    const { ctl, onCommit } = make()
    ctl.down(100, 300, 0, W)
    ctl.up(101, 80)
    expect(onCommit).not.toHaveBeenCalled()
    expect(ctl.dragged()).toBe(false)
  })
  it('geste interrompu par le système : rien', () => {
    const { ctl, onCommit } = make()
    ctl.down(100, 300, 0, W)
    ctl.move(300, 300, 100)
    ctl.cancel()
    ctl.up(300, 200)
    expect(onCommit).not.toHaveBeenCalled()
  })
})
