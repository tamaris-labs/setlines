import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

import { screens } from '../test/sourceScreens'

// Libellés des boutons pleins (décision 8 du 3 décembre, cahier des composants 0.7, § 3.4) : un
// verbe et un objet, « Créer le risque » ; aucun mot écarté ; « Valider » jamais seul. Les
// libellés d'un mot, gelés jusqu'en 0.7.2, sont tous passés à un verbe et un objet en 0.7.3.
const src = resolve(__dirname, '..')
const LABEL = /variant="primary"[\s\S]{0,600}?>\s*\{tr\('((?:[^'\\]|\\.)*)'(?:,[^)]*)?\)\}\s*<\/Button>/g
//  est ASCII en JavaScript : « Éditer » n'y aurait jamais de frontière (relecture de la 0.7.1)
const BANNED = /(?<!\p{L})(Sauvegarder|Confirmer|OK|Éditer|Enlever)(?!\p{L})/u

// Vidée en 0.7.3 (lot 3) : plus aucun bouton plein d'un seul mot
const FROZEN = new Set<string>([])

/** Bouton plein de la coque des fenêtres : `submitLabel={tr('…')}`, ou un choix entre deux */
const SUBMIT = /submitLabel=\{([^}]*)\}/g
const TR = /\btr\('((?:[^'\\]|\\.)*)'/g
const clean = (label: string) => label.replace(/\\'/g, "'").trim()

function primaryLabels(): { file: string; label: string }[] {
  return screens().flatMap((file) => {
    const text = readFileSync(resolve(src, file), 'utf8')
    return [
      ...[...text.matchAll(LABEL)].map((m) => ({ file, label: clean(m[1] ?? '') })),
      ...[...text.matchAll(SUBMIT)].flatMap((m) => [...(m[1] ?? '').matchAll(TR)].map((t) => ({ file, label: clean(t[1] ?? '') }))),
    ]
  })
}

describe('libellés des boutons pleins', () => {
  it('portent un verbe et un objet, hors liste gelée', () => {
    const single = primaryLabels().filter(({ label }) => label.split(/\s+/).length < 2 && !FROZEN.has(label))
    expect(single.map(({ file, label }) => `${file} : « ${label} »`)).toEqual([])
  })

  it('n’emploient aucun mot écarté', () => {
    // « Sauvegarder maintenant » (exploitation) : une sauvegarde de la base, pas un enregistrement
    const backup = new Set(['Sauvegarder maintenant'])
    const banned = primaryLabels().filter(({ label }) => BANNED.test(label) && !backup.has(label))
    expect(banned.map(({ file, label }) => `${file} : « ${label} »`)).toEqual([])
  })

  it('la liste gelée ne fait que baisser', () => {
    const used = new Set(primaryLabels().map(({ label }) => label))
    expect([...FROZEN].filter((l) => !used.has(l))).toEqual([])
  })
})
