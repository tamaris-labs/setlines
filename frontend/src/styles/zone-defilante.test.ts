import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

// Compétences au téléphone (essai du propriétaire, 17/12) : les textes pour lecteur d'écran d'un
// tableau large sortaient de sa zone qui défile et élargissaient la page sous Chrome Android
const css = readFileSync(resolve(__dirname, 'index.css'), 'utf8')

describe('zone qui défile de côté', () => {
  it('ancre ce qui est placé en absolu dedans', () => {
    expect(css).toMatch(/:where\(\.overflow-x-auto, \.overflow-auto, \.overflow-x-scroll\) \{\s*position: relative;/)
  })
})
