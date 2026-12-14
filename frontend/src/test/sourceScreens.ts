import { readdirSync, statSync } from 'node:fs'
import { join, relative, resolve } from 'node:path'

// Écrans lus par les tests de source des boutons (0.7.1). Hors d'un fichier de test : importé depuis
// un test, un fichier de test rejouerait ses describe dans l'autre (relecture de la 0.7.1).
const src = resolve(__dirname, '..')

export function screens(dir = src): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name)
    const rel = relative(src, path).replace(/\\/g, '/')
    if (statSync(path).isDirectory()) return /^(components\/ui|console|test)$/.test(rel) ? [] : screens(path)
    return name.endsWith('.tsx') && !name.includes('.test.') ? [rel] : []
  })
}
