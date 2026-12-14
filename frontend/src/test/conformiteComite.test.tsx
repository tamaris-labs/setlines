// Conformité au dossier de comité résumée (0.5.4, retour du 29/11 au téléphone) : une ligne par
// check-list, le détail replié, un point qui bloque le passage reste affiché en clair.
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import type { CommitteeLine } from '../api'
import { CompliancePoints } from '../domains/governance/CommitteeCompliance'

const point = (template: string, label: string, blocking = false) => ({ template, label, blocking, gate: 'launch' })
const line = (compliance: ReturnType<typeof point>[]) => ({ id: 'p1', name: 'Messagerie et agendas', compliance }) as unknown as CommitteeLine
const html = (l: CommitteeLine) => renderToStaticMarkup(<CompliancePoints line={l} />).replace(/ | /g, ' ')

const aipd = ['Traitements recensés', 'Nécessité évaluée', 'Analyse validée par le DPO', 'Mentions rédigées'].map((l) => point('AIPD', l))
const homologation = ['Cadre défini', 'Démarche choisie', 'Acteurs désignés', 'Analyse des risques', 'Homologation prononcée'].map((l) => point('Homologation', l))

describe('Conformité au dossier de comité, résumée (0.5.4)', () => {
  it('une ligne par check-list, avec le nombre de points à faire', () => {
    const out = html(line([...aipd, ...homologation]))
    expect(out).toContain('AIPD : 4 points à faire · Homologation : 5')
    expect(out.match(/à faire/g)).toHaveLength(1)
  })

  it('le détail est replié, à ouvrir à la demande', () => {
    const out = html(line([...aipd, ...homologation]))
    expect(out).toMatch(/<details(?![^>]*\bopen\b)/)
    expect(out.indexOf('Traitements recensés')).toBeGreaterThan(out.indexOf('</summary>'))
  })

  it('un point qui bloque le passage reste en clair, hors du repli, marqué ■', () => {
    const out = html(line([...aipd, point('Homologation', 'Homologation prononcée', true)]))
    const bloque = out.indexOf('Homologation : Homologation prononcée')
    expect(bloque).toBeGreaterThan(-1)
    expect(bloque).toBeLessThan(out.indexOf('<details'))
    expect(out).toContain('■')
    expect(out).toContain('bloque le lancement')
    // Le résumé compte tous les points de la check-list, bloquant compris
    expect(out).toContain('AIPD : 4 points à faire · Homologation : 1')
  })

  it('à la clôture, l’article suit le genre : « bloque la clôture » (vérification 0.7.4)', () => {
    const out = html(line([{ ...point('Recette', 'PV de recette signé', true), gate: 'closeout' }]))
    expect(out).toContain('bloque la clôture')
    expect(out).not.toContain('bloque le clôture')
  })

  it('un seul point : au singulier ; aucun point : rien', () => {
    expect(html(line([point('AIPD', 'Mentions rédigées')]))).toContain('AIPD : 1 point à faire')
    expect(html(line([]))).toBe('')
  })
})
