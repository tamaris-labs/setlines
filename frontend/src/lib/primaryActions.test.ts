import { readdirSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

// Une action principale par zone, hors fiche projet (0.1.0) : un bouton « principal » se
// reconnaît à variant="primary". Ces contrôles lisent les sources, comme registre.test.ts.
const src = resolve(__dirname, '..')
const read = (file: string) => readFileSync(resolve(src, file), 'utf8')
const sources = (dir: string) =>
  readdirSync(resolve(src, dir))
    .filter((f) => f.endsWith('.tsx'))
    .map((f) => ({ file: `${dir}/${f}`, text: read(`${dir}/${f}`) }))

describe('une action principale par zone', () => {
  it('l’en-tête d’une carte n’a jamais de bouton principal : l’écran garde le sien', () => {
    const domains = readdirSync(resolve(src, 'domains')).map((d) => `domains/${d}`)
    const offenders = [...domains.flatMap(sources), ...sources('components')]
      .filter((s) => /actions=\{[^}]{0,400}?variant="primary"/s.test(s.text))
      .map((s) => s.file)
    expect(offenders).toEqual([])
  })

  it('les gestes d’appoint restent secondaires', () => {
    // Plein écran (outils du planning), réponse répétée sur chaque ligne d’une liste,
    // arrêt d’un enregistrement (la séance garde son action principale), ajout d’un risque transverse
    // (ligne « Ajouter… » en fin de carte depuis la 0.8.3)
    const secondary: [string, string][] = [
      ['domains/planning/PlanningPage.tsx', "tr('Plein écran')"],
      ['domains/collaboration/InboxRow.tsx', "tr('Répondre')"],
      ['domains/governance/MeetingPage.tsx', "tr('■ Arrêter et déposer"],
      ['domains/portfolio/PortfolioRisks.tsx', "tr('Ajouter un risque transverse')"],
    ]
    for (const [file, label] of secondary) {
      const line = read(file).split('\n').find((l) => l.includes(label))
      expect(line, `${file} : ${label}`).toBeDefined()
      expect(line, `${file} : ${label}`).not.toContain('variant="primary"')
    }
  })

  it('le paramétrage proposé : « Proposer » cède la place à « Créer » une fois la proposition affichée', () => {
    expect(read('domains/organisation/SetupLists.tsx')).toContain("variant={items.length > 0 ? 'secondary' : 'primary'}")
  })
})
