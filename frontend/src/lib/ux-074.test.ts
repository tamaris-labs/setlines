import { describe, expect, it } from 'vitest'

import { DIALOG_CLOSE, DIALOG_FOOTER, DIALOG_HEAD_SIDE } from '../components/ui/dialogClasses'
import assistantPanel from '../components/AssistantPanel.tsx?raw'
import complianceBlock from '../domains/projects/ComplianceBlock.tsx?raw'
import formShell from '../components/ui/FormShell.tsx?raw'
import dataTable from '../components/ui/DataTable.tsx?raw'
import lineup from '../domains/requests/LineupPage.tsx?raw'
import mobileSynthesis from '../domains/projects/MobileSynthesis.tsx?raw'
import requestForm from '../domains/requests/RequestForm.tsx?raw'

/**
 * Garde-fous de la 0.7.4 (six points d'ergonomie relevés aux essais de la 0.7.3 au téléphone ;
 * plan-0.7.4.md, lot 6). Le focus de repli et la barre du bas ont leurs tests de rendu
 * (`components/ui/focusOrigin.test.tsx`, `components/BottomBar.test.tsx`).
 */
describe('fiche plein écran au téléphone', () => {
  it('marge de l’encoche en haut, de la barre du système en bas', () => {
    expect(DIALOG_HEAD_SIDE).toContain('var(--sl-safe-top)')
    expect(DIALOG_FOOTER).toContain('var(--sl-safe-bottom)')
    // FormShell : l'en-tête des deux variantes plein écran, le pied l'avait déjà
    expect(formShell.match(/pt-\[calc\(var\(--sl-dialog-pad\)\+var\(--sl-safe-top\)\)\]/g)).toHaveLength(2)
    expect(formShell).toContain('pb-[calc(0.75rem+var(--sl-safe-bottom))]')
  })

  it('l’anneau de focus du bouton Fermer est tracé à l’intérieur, jamais rogné', () => {
    expect(DIALOG_CLOSE).toContain('focus-visible:outline-offset-[-2px]')
  })
})

describe('liste dense de DataTable au téléphone', () => {
  it('la légende visible n’est pas lue une seconde fois : la liste porte le nom', () => {
    expect(dataTable.match(/<p className="sl-table-caption m-0" aria-hidden="true">/g)).toHaveLength(2)
    expect(dataTable.match(/<ul [^>]*aria-label=\{caption\}/g)).toHaveLength(2)
  })

  it('le titre d’une demande se lit « Ouvrir D-n titre », sans sa ligne de contexte', () => {
    expect(lineup).toContain("aria-label={tr('Ouvrir {name}', { name: `${formatCode('request', r.number)} ${r.title}` })}")
  })
})

describe('fiche d’un projet au téléphone (vérification complète 0.7.4)', () => {
  it('le pli « Détails » porte le chevron commun des plis, comme « Conformité »', () => {
    expect(mobileSynthesis).toContain('<details className="sl-group sl-detail"')
  })
})

describe('barre du bas et demandes (vérification complète 0.7.4)', () => {
  it('déposer, retirer ou trancher une demande relit la session : « Demandes » paraît ou s’en va sans recharger', () => {
    expect(requestForm).toContain("qc.invalidateQueries({ queryKey: ['me'] })")
    const apply = lineup.slice(lineup.indexOf('const apply = (r: RequestDetail)'), lineup.indexOf('const patch = useMutation'))
    expect(apply).toContain("qc.invalidateQueries({ queryKey: ['me'] })")
  })
})

describe('panel « après » 0.7.4 : assistant et conformité', () => {
  it('assistant : fenêtre de 420 px dès 768 px de large et 576 px de haut, plein écran sinon', () => {
    expect(assistantPanel).toContain('[@media(width>=48rem)_and_(height>=36rem)]:w-[420px]')
    expect(assistantPanel).toContain('top-[var(--sl-visual-top,0px)] bottom-[var(--sl-keyboard-inset,0px)]')
    expect(assistantPanel).not.toContain('md:inset-auto')
  })

  it('téléphone en paysage (écran bas) : tout le panneau défile, la zone de texte n’est pas coupée', () => {
    expect(assistantPanel).toContain("'[@media(height<36rem)]:overflow-y-auto'")
    expect(assistantPanel).toContain('[@media(height<36rem)]:flex-none')
    expect(assistantPanel).toContain('pl-[var(--sl-safe-left)] pr-[var(--sl-safe-right)]')
  })

  it('assistant plein écran : marges de l’encoche et de la barre du système, Fermer en bouton carré', () => {
    expect(assistantPanel).toContain('pt-[calc(0.75rem+var(--sl-safe-top))]')
    expect(assistantPanel).toContain('pb-[calc(0.75rem+var(--sl-safe-bottom))]')
    expect(assistantPanel).toMatch(/<Button size="icon" variant="ghost" onClick=\{close\}/)
    expect(assistantPanel).not.toContain('✕')
  })

  it('conformité : même gabarit que les plis voisins (filet, titre de groupe, chevron)', () => {
    expect(complianceBlock).toContain('className="sl-group ')
    expect(complianceBlock).toContain('sl-group-title')
    expect(complianceBlock).toContain('font-semibold text-danger')
  })
})
