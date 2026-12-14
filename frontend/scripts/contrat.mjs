// Contrat de l'API (étude méthode et dette, A3.2) : écrit src/api/contrat.ts, qui vérifie à la
// compilation que chaque réponse décrite par le serveur (schéma OpenAPI, types générés dans
// src/api/schema.ts) entre dans le type écrit à la main du même nom dans src/api/<domaine>.ts
// (réexportés par la façade src/api.ts) ; pour un corps de requête seulement, l'inverse.
//
//   node scripts/contrat.mjs <openapi.json>
//
// Écart connu : nom listé dans src/api/contrat-dette.txt, marqué @ts-expect-error (dette gelée,
// comme mypy côté serveur). Un écart nouveau fait échouer `tsc` ; un écart résorbé aussi, tant
// qu'il reste dans la liste : on l'en retire. Appelé par scripts/contrat-api.sh.
import { readdirSync, readFileSync, writeFileSync } from 'node:fs'

const openapi = JSON.parse(readFileSync(process.argv[2], 'utf8'))
const schemas = new Set(Object.keys(openapi.components.schemas))
// Schémas atteints depuis les corps de requête (envoyés par l'interface) et depuis les réponses
const refs = (x) => [...JSON.stringify(x ?? {}).matchAll(/#\/components\/schemas\/([^"]+)/g)].map((m) => m[1])
function reach(roots) {
  const seen = new Set()
  const todo = [...roots]
  while (todo.length) {
    const n = todo.pop()
    if (seen.has(n)) continue
    seen.add(n)
    todo.push(...refs(openapi.components.schemas[n]))
  }
  return seen
}
const ops = Object.values(openapi.paths).flatMap((p) => Object.values(p))
const sent = reach(ops.flatMap((op) => refs(op.requestBody)))
const received = reach(ops.flatMap((op) => refs(op.responses)))
// Types écrits à la main : un fichier par domaine (A3.2), hors types générés et contrat lui-même
const api = readdirSync('src/api')
  .filter((f) => f.endsWith('.ts') && f !== 'schema.ts' && f !== 'contrat.ts')
  .map((f) => readFileSync(`src/api/${f}`, 'utf8'))
  .join('\n')
// Types sans paramètre seulement
const hand = [...api.matchAll(/^export (?:interface|type) (\w+)(?=\s*(?:=|\{|extends\b))/gm)].map((m) => m[1])
const dette = new Set(
  readFileSync('src/api/contrat-dette.txt', 'utf8')
    .split('\n')
    .map((l) => l.trim())
    .filter((l) => l && !l.startsWith('#')),
)

const lines = [
  '// Écrit par scripts/contrat.mjs (A3.2) : ne pas modifier à la main.',
  '// Chaque ligne vérifie qu’une réponse du serveur entre dans le type de src/api/ du même nom.',
  "import type * as A from '../api'",
  "import type { components } from './schema'",
  '',
  "type S = components['schemas']",
  'declare function reponse<T>(): T',
  '',
]
const seen = []
for (const name of [...new Set(hand)].sort()) {
  const output = schemas.has(`${name}-Output`) ? `${name}-Output` : schemas.has(name) ? name : null
  const input = schemas.has(`${name}-Input`) ? `${name}-Input` : schemas.has(name) ? name : null
  if (!output) continue
  seen.push(name)
  if (dette.has(name)) lines.push('// @ts-expect-error écart connu (A3.2), voir contrat-dette.txt')
  // Ce que l'interface envoie seulement (corps de requête) : son type doit entrer dans celui
  // qu'attend le serveur ; sinon, la réponse du serveur doit entrer dans le type de l'interface.
  if (sent.has(input) && !received.has(output)) {
    lines.push(`export const _${name}: S['${input}'] = reponse<A.${name}>()`)
  } else {
    lines.push(`export const _${name}: A.${name} = reponse<S['${output}']>()`)
  }
}
writeFileSync('src/api/contrat.ts', lines.join('\n') + '\n')
const stale = [...dette].filter((n) => !seen.includes(n))
console.log(`src/api/contrat.ts : ${seen.length} types vérifiés, ${dette.size} écarts connus`)
if (stale.length) console.log(`Hors contrat, à retirer de contrat-dette.txt : ${stale.join(', ')}`)
