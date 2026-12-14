// @vitest-environment jsdom
import { beforeEach, describe, expect, it } from 'vitest'

import { counterValue, countsUp, firstArrival, MOTION, staggerDelay } from './motion'

describe('mouvement sobre', () => {
  beforeEach(() => sessionStorage.clear())

  it('un compteur de 10 ou moins ne défile pas', () => {
    expect(countsUp(10, false)).toBe(false)
    expect(countsUp(11, false)).toBe(true)
  })

  it('sans mouvement demandé, aucun compteur ne défile', () => {
    expect(countsUp(120, true)).toBe(false)
  })

  it('le compteur part de zéro, croît, et s’arrête sur la cible à 500 ms', () => {
    expect(counterValue(40, 0)).toBe(0)
    expect(counterValue(40, 250)).toBeGreaterThan(20)
    expect(counterValue(40, 250)).toBeLessThan(40)
    expect(counterValue(40, MOTION.counter)).toBe(40)
    expect(counterValue(40, 9000)).toBe(40)
  })

  it('les carrés de la mer s’allument à 25 ms d’écart, 600 ms au plus', () => {
    expect(staggerDelay(0)).toBe(0)
    expect(staggerDelay(3)).toBe(75)
    expect(staggerDelay(500)).toBe(600)
  })

  it('une animation d’arrivée ne se joue qu’une fois par session', () => {
    expect(firstArrival('test-a')).toBe(true)
    expect(firstArrival('test-a')).toBe(false)
    expect(firstArrival('test-b')).toBe(true)
  })
})
