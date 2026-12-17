import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative, resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

// Les composants ne lisent que les jetons (règle de style de l'interface) : ce test refuse dans les
// .tsx une couleur écrite en dur et une taille de texte hors jetons (tri du suivi du 16/12, design
// 0.7 § 3). Les tailles relatives (« 1.4em ») restent admises : elles suivent le jeton du parent.
const root = resolve(__dirname, '..')

function tsx(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name)
    if (statSync(path).isDirectory()) return tsx(path)
    return name.endsWith('.tsx') && !name.endsWith('.test.tsx') ? [path] : []
  })
}

/** Le code sans ses commentaires (les numéros d'issue « #311 » n'y sont pas des couleurs). */
function code(source: string): string {
  return source.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:'"`])\/\/.*$/gm, '$1').replace(/\{\/\*[\s\S]*?\*\/\}/g, '')
}

const COLOR = [
  /\[#[0-9a-fA-F]{3,8}\]/, // classe arbitraire : bg-[#123456]
  /['"`]#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?([0-9a-fA-F]{2})?['"`]/, // style={{ color: '#123456' }}
  /\b(rgba?|hsla?|oklch|lab|lch)\(/, // rgb(…), hsl(…), oklch(…)
]
const SIZE = [
  /\b(text|leading|tracking)-\[-?[0-9.]+(px|rem|pt)\]/, // text-[13px]
  /\bfontSize:\s*['"`]?[0-9.]+(px|rem|pt)?['"`]?/, // style={{ fontSize: 13 }}
]

function offenders(patterns: RegExp[]): string[] {
  const out: string[] = []
  for (const file of tsx(root)) {
    code(readFileSync(file, 'utf8'))
      .split('\n')
      .forEach((line, i) => {
        if (patterns.some((p) => p.test(line))) out.push(`${relative(root, file)}:${i + 1}`)
      })
  }
  return out
}

describe('jetons de style seulement dans les composants', () => {
  it('aucune couleur écrite en dur dans un .tsx', () => {
    expect(offenders(COLOR)).toEqual([])
  })
  it('aucune taille de texte hors jetons dans un .tsx', () => {
    expect(offenders(SIZE)).toEqual([])
  })
  it('le test voit bien ce qu’il refuse', () => {
    expect(COLOR.some((p) => p.test("className=\"bg-[#ff0000]\""))).toBe(true)
    expect(COLOR.some((p) => p.test("style={{ color: 'rgb(0 0 0)' }}"))).toBe(true)
    expect(SIZE.some((p) => p.test('className="text-[13px]"'))).toBe(true)
    expect(SIZE.some((p) => p.test('className="text-[1.4em]"'))).toBe(false)
    expect(code('// issue #311\nconst a = 1')).not.toContain('#311')
  })
})
