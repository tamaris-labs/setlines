// Fichiers d'un projet dans le stockage de l'entreprise (1.0.2) : chaque état dit quoi faire, la
// liste vient de la source, le chemin Samba se copie, et le panneau de Setlines reste en place
// quand l'organisation n'a pas choisi de stockage.
// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import type { StorageOut } from '../../api'
import { renderScreen, stubApi, stubBrowser, type Rendered } from '../../test/renderScreen'
import { StoragePanel } from './StoragePanel'

const base: StorageOut = {
  mode: 'source',
  kind: 'nextcloud',
  label: 'Nextcloud',
  state: 'ok',
  link: { name: 'M365', url: 'https://cloud.exemple.fr/f/100', author: 'Julie Bernard' },
  folder: { ref: '100', name: 'M365', folder: true, size: 0, modified: null, url: 'https://cloud.exemple.fr/f/100' },
  entries: [
    { ref: '101', name: 'Recette', folder: true, size: 0, modified: null, url: 'https://cloud.exemple.fr/f/101' },
    { ref: '102', name: 'cr.txt', folder: false, size: 12, modified: '2026-12-01T09:00:00Z', url: 'https://cloud.exemple.fr/f/102' },
  ],
  can_link: true,
  can_upload: true,
  earlier: 0,
  smb_path: '\\\\srv\\projets\\m365',
}

let view: Rendered
const mount = async (storage: Partial<StorageOut>) => {
  stubBrowser()
  stubApi({ '/projects/p1/storage': { ...base, ...storage } })
  view = await renderScreen(<StoragePanel projectId="p1" />)
  return view.container
}

beforeEach(() => {
  document.body.innerHTML = ''
})
afterEach(() => view?.unmount())

describe('fichiers du projet chez le stockage de l’entreprise', () => {
  it('liste le dossier de la source, ouvert chez elle, avec le dépôt', async () => {
    const c = await mount({})
    expect(c.textContent).toContain('cr.txt')
    expect(c.textContent).toContain('Recette')
    expect(c.querySelector('[aria-label="Ajouter un fichier"]')).not.toBeNull()
    const file = [...c.querySelectorAll('a')].find((a) => a.textContent === 'cr.txt')!
    expect(file.getAttribute('href')).toBe('https://cloud.exemple.fr/f/102')
    expect(file.getAttribute('rel')).toContain('noopener')
    expect(c.textContent).toContain('\\\\srv\\projets\\m365')
    expect(c.querySelector('[aria-label="Copier le chemin"]')).not.toBeNull()
  })

  it('compte à relier : le lien de connexion, jamais de liste', async () => {
    const c = await mount({ state: 'connect', entries: [], folder: null })
    const connect = [...c.querySelectorAll('a')].find((a) => a.textContent?.includes('Relier mon compte'))!
    expect(connect.getAttribute('href')).toBe('/api/documents/connect?project=p1')
    expect(c.textContent).not.toContain('cr.txt')
  })

  it('refus de la source : dit à qui demander', async () => {
    const c = await mount({ state: 'denied', entries: [], folder: null })
    expect(c.textContent).toContain('demandez-le à Julie Bernard')
  })

  it('aucun dossier : créer ou relier, pour qui modifie le projet', async () => {
    const c = await mount({ state: 'unlinked', entries: [], folder: null, link: null })
    expect(c.textContent).toContain('Nouveau dossier')
    expect(c.textContent).toContain('Ou relier un dossier existant')
    view.unmount()
    const r = await mount({ state: 'unlinked', entries: [], folder: null, link: null, can_link: false, smb_path: null })
    expect(r.textContent).not.toContain('Nouveau dossier')
    expect(r.querySelector('[aria-label="Ajouter un partage réseau"]')).toBeNull()
  })
})
