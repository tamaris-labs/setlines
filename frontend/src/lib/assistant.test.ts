import { describe, expect, it } from 'vitest'

import { blocks, documentTitle, fileStem, inline, isDocument, matchExperts, pageLabel, printableHtml, projectOf, pushTurn, scoreTone, sourcesOf, tourSteps } from './assistant'

describe('réponse de l’assistant', () => {
  it('met en forme sans HTML : titres, listes, gras', () => {
    const out = blocks('## Situation\nDeux projets en **grosse mer**.\nSuite du paragraphe.\n\n- Portail\n- Écoles\n1. Relancer')
    expect(out.map((b) => b.kind)).toEqual(['heading', 'paragraph', 'list'])
    expect(out[1]).toEqual({
      kind: 'paragraph',
      parts: [{ text: 'Deux projets en ' }, { text: 'grosse mer', strong: true }, { text: '. Suite du paragraphe.' }],
    })
    expect(out[2].kind === 'list' && out[2].items.length).toBe(3)
    // Le texte du modèle n'est jamais interprété comme du HTML
    expect(inline('<img src=x onerror=alert(1)>')).toEqual([{ text: '<img src=x onerror=alert(1)>' }])
  })

  it('rend l’italique sans toucher aux astérisques ordinaires (#307)', () => {
    expect(inline('Un *seul* mot, et _celui-ci_ aussi.')).toEqual([
      { text: 'Un ' },
      { text: 'seul', em: true },
      { text: ' mot, et ' },
      { text: 'celui-ci', em: true },
      { text: ' aussi.' },
    ])
    expect(inline('**gras** puis *italique*')).toEqual([{ text: 'gras', strong: true }, { text: ' puis ' }, { text: 'italique', em: true }])
    // Ni un calcul, ni un nom de variable, ni une étoile isolée
    for (const plain of ['3 * 4 * 5', 'budget_prevu_total', 'note * importante']) expect(inline(plain)).toEqual([{ text: plain }])
  })

  it('ouvre un écran de Setlines d’un clic, jamais un lien extérieur (0.1.2)', () => {
    expect(inline('Allez dans [Réglages, Fonctions](#/parametrage?onglet=fonctions).')).toEqual([
      { text: 'Allez dans ' },
      { text: 'Réglages, Fonctions', href: '#/parametrage?onglet=fonctions' },
      { text: '.' },
    ])
    for (const bad of ['[ici](https://exemple.fr)', '[ici](javascript:alert(1))', '[ici](#/x"onmouseover=1)']) {
      expect(inline(bad).some((p) => p.href)).toBe(false)
    }
  })

  it('cite les sources lues sans doublon', () => {
    expect(sourcesOf(['list_projects', 'get_plan', 'get_plan', 'inconnu'])).toEqual(['Liste des projets', 'Planning'])
    expect(sourcesOf(['get_discussion', 'get_arbitrations'])).toEqual(['Échanges et documents', 'Arbitrages'])
    expect(sourcesOf(['get_plan', 'propose_plan_shift', 'propose_action'])).toEqual(['Planning'])
  })

  it('garde un historique borné, côté navigateur seulement', () => {
    let h = [] as { role: 'user' | 'assistant'; text: string }[]
    for (let i = 0; i < 20; i++) h = pushTurn(h, { role: i % 2 ? 'assistant' : 'user', text: `${i}` })
    expect(h).toHaveLength(12)
    expect(h[0].text).toBe('8')
  })

  it('donne le contexte de l’écran', () => {
    expect(pageLabel({ page: 'peak' })).toBe('Arbitrage')
    expect(projectOf({ page: 'project-plan', id: 'abc' })).toBe('abc')
    expect(projectOf({ page: 'meeting', id: 'abc' })).toBeNull()
  })
})

describe('qualité et visite', () => {
  it('colore la note de complétude', () => {
    expect([scoreTone(90), scoreTone(60), scoreTone(10)]).toEqual(['calm', 'swell', 'rough'])
  })

  it('adapte la visite au profil', () => {
    const vendor = tourSteps({ isMember: false, isAdmin: false, canArbitrate: false, ai: false }).map((s) => s.target)
    expect(vendor).not.toContain('nav-lineup')
    expect(vendor).not.toContain('nav-peak')
    expect(vendor.at(-1)).toBe('nav-help')
    const admin = tourSteps({ isMember: true, isAdmin: true, canArbitrate: true, ai: true }).map((s) => s.target)
    expect(admin).toEqual(expect.arrayContaining(['nav-lineup', 'nav-peak', 'nav-setup', 'assistant']))
  })
})

describe('volet de rendu (rc.14)', () => {
  const note = '# Note aux élus\n\n| Projet | Météo |\n|---|---|\n| Portail | **houle** |\n| M365 | calme |\n\n- Décision attendue'

  it('lit les tableaux Markdown', () => {
    const table = blocks(note).find((b) => b.kind === 'table')
    expect(table).toEqual({
      kind: 'table',
      head: [[{ text: 'Projet' }], [{ text: 'Météo' }]],
      rows: [
        [[{ text: 'Portail' }], [{ text: 'houle', strong: true }]],
        [[{ text: 'M365' }], [{ text: 'calme' }]],
      ],
    })
  })

  it('reconnaît un document et lui donne un titre', () => {
    expect(isDocument(note)).toBe(true)
    expect(isDocument('Deux projets sont en houle.')).toBe(false)
    expect(documentTitle(note, 'question')).toBe('Note aux élus')
    expect(documentTitle('Court.', 'Quels projets dérapent ?')).toBe('Quels projets dérapent ?')
    expect(fileStem('Note aux élus — Portail')).toBe('note-aux-elus-portail')
  })

  it('échappe le texte du modèle à l’impression', () => {
    const html = printableHtml('<b>T</b>', 'Texte <script>alert(1)</script>\n\n| a |\n|---|\n| <img> |')
    expect(html).not.toContain('<script>')
    expect(html).not.toContain('<img>')
    expect(html).toContain('&lt;script&gt;')
    expect(html).toContain('<table>')
  })
})

describe('choix de l’expert', () => {
  const experts = [
    { name: 'DSI', description: 'Portefeuille numérique, budget, sécurité' },
    { name: 'Réseau', description: 'Pare-feu, Wi-Fi, DNS' },
    { name: 'Finances', description: 'AP/CP, coût complet' },
    { name: 'Sécurité des marchés', description: 'Exemple' },
  ]
  it('sans recherche, garde tout dans l’ordre', () => {
    expect(matchExperts(experts, ' ')).toEqual(experts)
  })
  it('trouve sur le sujet, sans accent ni majuscule', () => {
    expect(matchExperts(experts, 'wi-fi').map((e) => e.name)).toEqual(['Réseau'])
    expect(matchExperts(experts, 'RESEAU').map((e) => e.name)).toEqual(['Réseau'])
    expect(matchExperts(experts, 'cout complet').map((e) => e.name)).toEqual(['Finances'])
  })
  it('met les noms devant les descriptions', () => {
    expect(matchExperts(experts, 'securite').map((e) => e.name)).toEqual(['Sécurité des marchés', 'DSI'])
  })
  it('ne renvoie rien si aucun mot ne correspond', () => {
    expect(matchExperts(experts, 'plomberie')).toEqual([])
  })
})

describe('question selon l’écran (lot AC, rc.21)', () => {
  it('propose une question sur le planning, et rien pour un écran sans question', async () => {
    const { screenQuestion, viewOf } = await import('./assistant')
    expect(screenQuestion({ page: 'project-plan', id: 'p1' })).toMatch(/chemin critique/)
    expect(screenQuestion({ page: 'dashboard' })).toBeTruthy()
    expect(screenQuestion({ page: 'setup' })).toBeNull()
    expect(viewOf({ page: 'project-plan', id: 'p1' })).toBe('project-plan')
  })
})
