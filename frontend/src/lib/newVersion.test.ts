import { describe, expect, it } from 'vitest'

import { isNewVersion } from './newVersion'

describe('isNewVersion', () => {
  it('propose de recharger quand le build change', () => {
    expect(isNewVersion('71bc08a92e88', 'a1b2c3d4e5f6')).toBe(true)
  })
  it('se tait sur le même build, sans réponse, ou en développement', () => {
    expect(isNewVersion('71bc08a92e88', '71bc08a92e88')).toBe(false)
    expect(isNewVersion('71bc08a92e88', null)).toBe(false)
    expect(isNewVersion(null, '71bc08a92e88')).toBe(false)
    expect(isNewVersion('dev', 'dev')).toBe(false)
  })
})

import { sameBuild } from './build'

describe('sameBuild', () => {
  it('compare interface et serveur seulement hors développement', () => {
    expect(sameBuild('71bc08a92e88', '71bc08a92e88')).toBe(true)
    expect(sameBuild('71bc08a92e88', 'a75218bd06cc')).toBe(false)
    expect(sameBuild('dev', 'a75218bd06cc')).toBeNull()
    expect(sameBuild('71bc08a92e88', null)).toBeNull()
  })
})
