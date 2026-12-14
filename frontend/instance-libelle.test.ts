import { execFileSync } from 'node:child_process'
import { existsSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

import { describe, expect, it } from 'vitest'

const script = new URL('./instance-libelle.sh', import.meta.url).pathname
const manifest = readFileSync(new URL('./public/manifest.webmanifest', import.meta.url), 'utf8')
const index = readFileSync(new URL('./index.html', import.meta.url), 'utf8')
const icons = new URL('./public/', import.meta.url).pathname

function run(label: string | undefined) {
  const dir = mkdtempSync(join(tmpdir(), 'instance-'))
  writeFileSync(join(dir, 'manifest.webmanifest'), manifest)
  writeFileSync(join(dir, 'index.html'), index)
  const env: Record<string, string> = { PATH: process.env.PATH ?? '', SETLINE_HTML_DIR: dir }
  if (label !== undefined) env.SETLINE_INSTANCE_LABEL = label
  execFileSync('sh', [script], { env, stdio: 'pipe' })
  return {
    manifest: JSON.parse(readFileSync(join(dir, 'manifest.webmanifest'), 'utf8')) as { name: string; short_name: string; icons: { src: string }[] },
    html: readFileSync(join(dir, 'index.html'), 'utf8'),
  }
}

describe('nom et icône de l’application installée selon l’instance', () => {
  it.each([
    ['demo', 'Setlines Démo', 'demo'],
    ['essai', 'Setlines Essai', 'essai'],
  ])('%s : « %s » et icônes barrées d’un bandeau', (label, name, suffix) => {
    const out = run(label)
    expect(out.manifest.name).toBe(name)
    expect(out.manifest.short_name).toBe(name)
    for (const icon of out.manifest.icons) {
      expect(icon.src).toContain(`-${suffix}.png`)
      expect(existsSync(join(icons, icon.src))).toBe(true)
    }
    expect(out.html).toContain(`<title>${name}</title>`)
    expect(out.html).toContain(`<meta name="application-name" content="${name}" />`)
    expect(out.html).toContain(`<meta name="apple-mobile-web-app-title" content="${name}" />`)
    expect(out.html).toContain(`/icons/apple-touch-icon-${suffix}.png`)
    expect(existsSync(join(icons, `icons/apple-touch-icon-${suffix}.png`))).toBe(true)
  })

  it.each([undefined, '', 'autre'])('instance d’un client (%s) : « Setlines », icône seule', (label) => {
    const out = run(label)
    expect(out.manifest.name).toBe('Setlines')
    expect(out.manifest.icons.map((i) => i.src)).toEqual(JSON.parse(manifest).icons.map((i: { src: string }) => i.src))
    expect(out.html).toBe(index)
  })
})
