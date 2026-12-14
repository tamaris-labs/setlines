import { execFileSync } from 'node:child_process'
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

import { describe, expect, it } from 'vitest'

import { CSP_TEMPLATE, NGINX_HEADERS, TILES_MARK, cspFor, tilesOrigin } from './csp'

const nginx = readFileSync(new URL('./nginx.conf', import.meta.url), 'utf8')
const script = new URL('./csp-tuiles.sh', import.meta.url).pathname

describe('en-têtes de sécurité', () => {
  it('nginx sert exactement les en-têtes de csp.ts', () => {
    for (const [name, value] of Object.entries(NGINX_HEADERS)) {
      expect(nginx).toContain(`add_header ${name} "${value}" always;`)
    }
  })

  it('la CSP interdit les scripts en ligne et l’inclusion dans un cadre', () => {
    expect(CSP_TEMPLATE).toMatch(/script-src 'self'(;|$)/)
    expect(CSP_TEMPLATE).toContain("frame-ancestors 'none'")
    expect(CSP_TEMPLATE).toContain("object-src 'none'")
  })

  it('aucun domaine tiers, hors le serveur de tuiles et seulement pour les images', () => {
    expect(CSP_TEMPLATE).not.toMatch(/https?:\/\//)
    const csp = cspFor('https://data.geopf.fr')
    const thirdParty = csp.split('; ').filter((d) => /https:\/\//.test(d))
    expect(thirdParty).toEqual(["img-src 'self' data: blob: https://data.geopf.fr"])
    expect(cspFor('')).not.toMatch(/https?:\/\//)
  })
})

describe('serveur de tuiles (retour du 30 octobre)', () => {
  it('mots-clés, adresse complète, réglage vide ou invalide', () => {
    expect(tilesOrigin(undefined)).toBe('https://data.geopf.fr')
    expect(tilesOrigin('ign')).toBe('https://data.geopf.fr')
    expect(tilesOrigin('osm')).toBe('https://tile.openstreetmap.org')
    expect(tilesOrigin('https://tuiles.exemple.fr:8443/{z}/{x}/{y}.png')).toBe('https://tuiles.exemple.fr:8443')
    expect(tilesOrigin('')).toBe('')
    expect(tilesOrigin('http://non-chiffre.fr/{z}/{x}/{y}.png')).toBe('')
    expect(tilesOrigin('https://a.fr" ; script-src *')).toBe('')
  })

  it('csp-tuiles.sh calcule la même CSP que csp.ts au démarrage de nginx', () => {
    for (const setting of [undefined, 'ign', 'osm', '', 'https://tuiles.exemple.fr/{z}/{x}/{y}.png', 'https://a.fr" ; x']) {
      const dir = mkdtempSync(join(tmpdir(), 'csp-'))
      const conf = join(dir, 'default.conf')
      writeFileSync(conf, nginx)
      const env: Record<string, string> = { PATH: process.env.PATH ?? '', SETLINE_NGINX_CONF: conf }
      if (setting !== undefined) env.SETLINE_MAP_TILES = setting
      execFileSync('sh', [script], { env, stdio: 'pipe' })
      const out = readFileSync(conf, 'utf8')
      expect(out).not.toContain(TILES_MARK)
      expect(out).toContain(`add_header Content-Security-Policy "${cspFor(tilesOrigin(setting))}" always;`)
    }
  })
})
