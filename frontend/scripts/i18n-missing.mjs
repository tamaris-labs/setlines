#!/usr/bin/env node
/**
 * Textes de l'interface sans traduction anglaise (lot PE, rc.20).
 *
 *   node scripts/i18n-missing.mjs            # nombre de textes manquants
 *   node scripts/i18n-missing.mjs out.json   # et leur liste, avec un fichier où chacun paraît
 *
 * Lit chaque premier argument littéral de tr('…') dans src/, et le compare à src/lib/locales/en.ts.
 */
import fs from 'node:fs'
import path from 'node:path'
import ts from 'typescript'

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..')
const SRC = path.join(ROOT, 'src')

export function keysOf(dir = SRC) {
  const keys = new Map()
  const walk = (d) => {
    for (const e of fs.readdirSync(d, { withFileTypes: true })) {
      const p = path.join(d, e.name)
      if (e.isDirectory()) {
        if (e.name !== 'locales') walk(p)
        continue
      }
      if (!/\.tsx?$/.test(e.name) || /\.test\.tsx?$/.test(e.name) || e.name.endsWith('.d.ts')) continue
      const sf = ts.createSourceFile(p, fs.readFileSync(p, 'utf8'), ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX)
      const visit = (n) => {
        if (ts.isCallExpression(n) && ts.isIdentifier(n.expression) && n.expression.text === 'tr') {
          const a = n.arguments[0]
          if (a && (ts.isStringLiteral(a) || ts.isNoSubstitutionTemplateLiteral(a)) && !keys.has(a.text)) keys.set(a.text, path.relative(SRC, p))
        }
        ts.forEachChild(n, visit)
      }
      visit(sf)
    }
  }
  walk(dir)
  return keys
}

export function englishKeys() {
  const text = fs.readFileSync(path.join(SRC, 'lib', 'locales', 'en.ts'), 'utf8')
  const sf = ts.createSourceFile('en.ts', text, ts.ScriptTarget.Latest, true)
  const out = new Set()
  const visit = (n) => {
    if (ts.isPropertyAssignment(n) && (ts.isStringLiteral(n.name) || ts.isIdentifier(n.name))) out.add(n.name.text)
    ts.forEachChild(n, visit)
  }
  visit(sf)
  return out
}

if (process.argv[1] && import.meta.url.endsWith(path.basename(process.argv[1]))) {
  const en = englishKeys()
  const missing = [...keysOf()].filter(([k]) => !en.has(k))
  console.log(`${missing.length} textes sans anglais`)
  if (process.argv[2]) fs.writeFileSync(process.argv[2], JSON.stringify(Object.fromEntries(missing), null, 1))
}
