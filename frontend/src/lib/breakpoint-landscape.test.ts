import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

import { LANDSCAPE_PHONE_QUERY, rotationStep } from './breakpoint'

// Téléphone en paysage (retour du propriétaire du 07/12, « A », 0.9.3) : le planning était
// inexploitable en hauteur. Sous 500 px de haut, le « + » se masque et le sélecteur de rubrique ne
// colle plus ; le plein écran du planning s'ouvre en tournant le téléphone.
const navigation = readFileSync(resolve(__dirname, '../styles/navigation.css'), 'utf8')

function landscapeBlock(): string {
  const start = navigation.indexOf('@media (orientation: landscape) and (height < 31.25rem)')
  if (start < 0) throw new Error('Bloc du paysage introuvable')
  const next = navigation.indexOf('\n}', start)
  return navigation.slice(start, next)
}

describe('téléphone en paysage', () => {
  it('la requête du plein écran est celle de la feuille de style', () => {
    expect(navigation).toContain(`@media ${LANDSCAPE_PHONE_QUERY}`)
  })

  it('seul le « + » rond se masque : une action nommée (« Décider · 3 ») reste (relecture de la 0.9.3)', () => {
    const block = landscapeBlock()
    expect(block).toMatch(/\.sl-fab\[data-round\]\s*\{[^}]*display:\s*none/)
    expect(block).not.toMatch(/\.sl-fab\s*\{/)
  })

  it('le sélecteur de rubrique ne colle plus en haut', () => {
    expect(landscapeBlock()).toMatch(/\.sl-section-select\s*\{[^}]*position:\s*static/)
  })

  it('tourner en paysage ouvre le plein écran, revenir en portrait ferme celui ouvert ainsi', () => {
    expect(rotationStep(false, true, false)).toBe('open')
    expect(rotationStep(true, false, true)).toBe('close')
    // Fermé à la main en paysage : il ne se rouvre pas tant qu'on ne tourne pas de nouveau
    expect(rotationStep(true, true, false)).toBeNull()
    // Ouvert par le bouton en portrait : revenir en portrait ne le ferme pas
    expect(rotationStep(true, false, false)).toBeNull()
    expect(rotationStep(false, false, false)).toBeNull()
  })

  it('ouvert par le bouton, tourner ne le fait pas passer pour ouvert en tournant (relecture de la 0.9.3)', () => {
    // Déjà ouvert : pas d'étape, donc revenir en portrait ne le referme pas
    expect(rotationStep(false, true, false, false)).toBeNull()
    expect(rotationStep(true, false, false)).toBeNull()
  })
})

// Agenda au téléphone (vérification des profils de la 0.9.2, « A » du 08/12) : les types d'événement
// sont des filtres, pas des vues ; ils passent à la ligne au lieu de défiler hors de l'écran.
const mobileCss = readFileSync(resolve(__dirname, '../styles/mobile.css'), 'utf8')
const agenda = readFileSync(resolve(__dirname, '../domains/governance/AgendaPage.tsx'), 'utf8')

describe('rangées de filtres au téléphone', () => {
  it('une rangée marquée sl-wrap ne défile pas', () => {
    expect(mobileCss).toMatch(/\[role='group'\]\.flex-wrap:not\(\.sl-wrap\):has\(> button\[aria-pressed\]\)/)
  })

  it('les types d’événement de l’Agenda passent à la ligne', () => {
    expect(agenda).toMatch(/aria-label=\{tr\('Type d’événement'\)\} className="sl-wrap /)
  })
})
