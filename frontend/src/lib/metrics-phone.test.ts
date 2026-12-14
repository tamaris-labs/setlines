import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

// Lu sur disque : Vitest ne charge pas le contenu des fichiers CSS importés
const registre = readFileSync(new URL('../styles/registre.css', import.meta.url), 'utf8')
/** Bloc « téléphone » (sous 1 024 px) qui contient le relevé de chiffres */
const phone = registre.split('@media (width < 64rem)').find((b) => b.includes('Tuiles des autres styles')) ?? ''

/** Chiffres en tête d'écran au téléphone (0.8.0, propriétaire, 04/12) */
describe('relevé de chiffres au téléphone', () => {
  it('tient sur deux colonnes, sans ligne qui défile : avancement compris, rien ne sort de l’écran', () => {
    expect(phone).toMatch(/grid-template-columns: repeat\(2, minmax\(0, 1fr\)\)/)
    expect(phone).not.toMatch(/\.sl-metrics[^{]*\{[^}]*overflow-x: auto/)
  })

  it('la zone tactile des filtres de la météo déborde au lieu de grandir la ligne', () => {
    expect(phone).toMatch(/\.sl-metric-value \.sl-hit \{\s*min-height: 0;/)
    expect(phone).toMatch(/\.sl-metric-value \.sl-hit::after \{\s*inset-block: calc\(50% - var\(--sl-target-min\) \/ 2\);/)
  })
})
