// Mon compte chez le stockage de l'entreprise (1.0.7) : un serveur WebDAV sans OAuth se relie par
// identifiant et mot de passe d'application ; les autres sources gardent leur page de connexion.
// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import type { MyStorageOut } from '../../api'
import { renderScreen, stubApi, stubBrowser, type Rendered } from '../../test/renderScreen'
import { MyStorageCard } from './MyStorageCard'

const base: MyStorageOut = { kind: 'webdav', label: 'WebDAV', connected: false, account_name: null, password: true }

let view: Rendered
const mount = async (mine: Partial<MyStorageOut>) => {
  stubBrowser()
  stubApi({ '/me/documents': { ...base, ...mine } })
  view = await renderScreen(<MyStorageCard />)
  return view.container
}

beforeEach(() => {
  document.body.innerHTML = ''
})
afterEach(() => view?.unmount())

describe('mon compte de stockage', () => {
  it('serveur WebDAV : identifiant et mot de passe d’application, sans lien de connexion', async () => {
    const c = await mount({})
    expect(c.querySelector('input[autocomplete="username"]')).not.toBeNull()
    const secret = c.querySelector('input[type="password"]')!
    expect(secret.getAttribute('autocomplete')).toBe('new-password')
    expect(c.textContent).toContain('Mot de passe d’application')
    expect([...c.querySelectorAll('a')].some((a) => a.getAttribute('href')?.includes('/documents/connect'))).toBe(false)
  })

  it('relié : le nom du compte, jamais le mot de passe', async () => {
    const c = await mount({ connected: true, account_name: 'julie' })
    expect(c.textContent).toContain('Compte julie')
    expect(c.querySelector('input[type="password"]')).toBeNull()
  })

  it('Nextcloud : la page de connexion de la source', async () => {
    const c = await mount({ kind: 'nextcloud', label: 'Nextcloud', password: false })
    const link = [...c.querySelectorAll('a')].find((a) => a.textContent?.includes('Relier mon compte'))!
    expect(link.getAttribute('href')).toBe('/api/documents/connect')
    expect(c.querySelector('input[type="password"]')).toBeNull()
  })
})
