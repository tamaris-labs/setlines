#!/usr/bin/env node
/**
 * Lot PA (rc.20) : enveloppe les textes français de l'interface dans `tr(…)`.
 *
 *   node scripts/i18n-wrap.mjs            # réécrit les fichiers de src/
 *   node scripts/i18n-wrap.mjs --dry      # compte seulement
 *   node scripts/i18n-wrap.mjs --keys out.json   # écrit aussi les clés trouvées
 *
 * Il s'appuie sur le vérificateur de types : une chaîne dont le type attendu est une union de
 * littéraux (`'calm' | 'swell'`) est une valeur technique et n'est pas touchée. Il est rejouable :
 * un texte déjà dans `tr(…)` n'est pas repris. Les nouveaux écrans s'écrivent directement avec
 * `tr` ; `src/lib/i18n.test.ts` signale un texte oublié.
 */
import fs from 'node:fs'
import path from 'node:path'
import ts from 'typescript'

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..')
const SRC = path.join(ROOT, 'src')
const I18N = path.join(SRC, 'lib', 'i18n.ts')
const args = process.argv.slice(2)
const DRY = args.includes('--dry')
const keysOut = args.includes('--keys') ? args[args.indexOf('--keys') + 1] : null
const only = args.includes('--only') ? args[args.indexOf('--only') + 1] : null

const cfg = ts.getParsedCommandLineOfConfigFile(path.join(ROOT, 'tsconfig.json'), {}, {
  ...ts.sys,
  onUnRecoverableConfigFileDiagnostic: (d) => {
    throw new Error(ts.flattenDiagnosticMessageText(d.messageText, '\n'))
  },
})
const program = ts.createProgram(cfg.fileNames, cfg.options)
const checker = program.getTypeChecker()

const TW = new Set(
  'flex grid block hidden inline truncate relative absolute fixed sticky contents italic underline uppercase lowercase capitalize border rounded shadow outline ring transition grow shrink container invisible visible static table isolate antialiased group peer sr-only grayscale blur resize select-none tabular-nums'.split(
    ' ',
  ),
)
const SKIP_ATTRS = new Set(
  'className class id key type name href to role variant size tone icon htmlFor autoComplete inputMode method target rel value defaultValue src lang dir form accept pattern step min max style kind mode as side align viewBox d fill stroke xmlns points transform width height colSpan rowSpan scope enterKeyHint spellCheck download sizes testId wrap layout field sort color status direction orientation position strokeWidth strokeLinecap strokeLinejoin cx cy r x y x1 x2 y1 y2 rx ry offset stopColor textAnchor dominantBaseline fontFamily fontSize fontWeight capture autoCapitalize media loading decoding referrerPolicy sandbox allow integrity crossOrigin hrefLang charSet content httpEquiv itemProp encType'.split(
    ' ',
  ),
)
const SKIP_PROPS = new Set(
  'id key type kind status mode href to path url icon variant tone color className field sort value code slug route hash anchor method accept mime format locale lang tab view style weather role scope level sector currency unit'.split(
    ' ',
  ),
)
const SKIP_CALLS = new Set(
  'cn clsx querySelector querySelectorAll getElementById closest matches getItem setItem removeItem addEventListener removeEventListener setAttribute getAttribute removeAttribute hasAttribute fetch URL URLSearchParams get has append set delete startsWith endsWith includes split replace replaceAll match matchAll test indexOf lastIndexOf padStart padEnd join localeCompare toLocaleString toLocaleDateString toLocaleTimeString DateTimeFormat NumberFormat Date require matchMedia createElement log warn error info debug tr locale useHashTarget postMessage dispatchEvent CustomEvent Event open execCommand getPropertyValue setProperty Blob File download downloadBlob request get post put patch del json RegExp'.split(
    ' ',
  ),
)
// attributs et propriétés d'affichage : leur valeur est du texte, même un mot seul en minuscules
// (« short="projets" », « { unit: 'jours' } ») ; une valeur technique reste écartée par son type
const DISPLAY = new Set(
  'title aria-label placeholder alt label description hint short note unit full legend caption emptyText empty summary subtitle heading tooltip help message answer confirmLabel cancelLabel actionLabel singular plural suffix prefix detail details lead eyebrow badge'.split(' '),
)
const sampleLike = (v) => (!/\s/.test(v.trim()) && /[@./0-9…]/.test(v)) || v.trim().split(/\s+/).every(cssLike) && /[-:[]/.test(v)
// fonctions d'affichage : leurs arguments sont toujours du texte
const TEXT_CALLS = new Set(['success', 'error', 'info', 'warning', 'message', 'notifyWithUndo', 'confirm', 'alert', 'prompt'])

// noms propres de produits : identiques dans toutes les langues
const PRODUCTS = new Set('Outlook Teams Slack Mattermost Edge Opera Firefox Chrome Safari Android Windows Linux Caddy Microsoft Arial Markdown Word Setlines setlines Kanban Scrum Gantt Burndown Burnup Poker'.split(' '))
const LETTERS2 = /[A-Za-zÀ-ÖØ-öø-ÿ]{2,}/
const ACCENT = /[À-ÖØ-öø-ÿŒœ’«»…]/

function cssLike(tok) {
  if (!/^[!-]?[a-z0-9:[\]/.%()_#,&>*+~=@-]+$/.test(tok)) return false
  return /[-:[\]0-9/]/.test(tok) || TW.has(tok)
}

/** Une chaîne qui se lit comme du texte pour une personne. */
function looksLikeText(s) {
  const v = s.trim()
  if (!LETTERS2.test(v)) return false
  if (/^(https?:|mailto:|tel:|data:|blob:|\/|#|\.\/|\.\.\/|--)/.test(v)) return false
  if (/^[\w.-]+\.(svg|png|jpe?g|webp|csv|json|pdf|pptx|xlsx|ics|md|html|txt|woff2?)$/i.test(v)) return false
  if (/^Bearer\b/.test(v)) return false
  if (/^</.test(v) || /url\(|var\(|="|^sk-|^\.\w+$/.test(v)) return false // balisage, CSS, clés
  if (/^[\w{}.-]+\.(\w+|\{\w+\})$/.test(v) && /[-{]/.test(v)) return false // nom de fichier
  if (PRODUCTS.has(v)) return false
  if (/^[a-z]+\/[\w.+-]+(;.*)?$/.test(v)) return false // type MIME
  const toks = v.split(/\s+/)
  if (toks.length === 1) {
    if (ACCENT.test(v)) return true
    // un mot seul : en capitale initiale (« Portefeuille »), ni CONSTANTE ni camelCase
    return /^[A-ZÀ-Ý][a-zà-ÿ'’-]+[.:!?…]?$/.test(v)
  }
  if (toks.every(cssLike)) return false
  return true
}

/** Blanc d'un texte JSX, comme le compilateur le réduit. */
function jsxNormalize(raw) {
  const lines = raw.split(/\r?\n/)
  if (lines.length === 1) return raw
  const out = []
  lines.forEach((line, i) => {
    let l = line.replace(/\t/g, ' ')
    if (i > 0) l = l.replace(/^\s+/, '')
    if (i < lines.length - 1) l = l.replace(/\s+$/, '')
    if (l) out.push(l)
  })
  return out.join(' ')
}

const ENTITIES = { nbsp: ' ', amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", laquo: '«', raquo: '»', rarr: '→', larr: '←', mdash: '—', ndash: '–', hellip: '…', middot: '·', times: '×' }
const decode = (s) =>
  s.replace(/&(#x?[0-9a-f]+|\w+);/gi, (all, e) => {
    if (e[0] === '#') return String.fromCodePoint(e[1] === 'x' || e[1] === 'X' ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10))
    return ENTITIES[e] ?? all
  })

const q = (s) => `'${s.replace(/\\/g, '\\\\').replace(/'/g, "\\'").replace(/\n/g, '\\n')}'`

function isLiteralish(type) {
  const parts = type.isUnion() ? type.types : [type]
  let literal = false
  for (const p of parts) {
    if (p.flags & (ts.TypeFlags.StringLiteral | ts.TypeFlags.NumberLiteral | ts.TypeFlags.BooleanLiteral | ts.TypeFlags.EnumLiteral)) literal = true
    else if (p.flags & (ts.TypeFlags.Undefined | ts.TypeFlags.Null | ts.TypeFlags.Void)) continue
    else return false
  }
  return literal
}

function textTyped(expr) {
  if (ts.isJsxElement(expr) || ts.isJsxSelfClosingElement(expr) || ts.isJsxFragment(expr)) return false
  const type = checker.getTypeAtLocation(expr)
  const parts = type.isUnion() ? type.types : [type]
  let some = false
  for (const p of parts) {
    if (p.flags & (ts.TypeFlags.StringLike | ts.TypeFlags.NumberLike)) some = true
    else if (p.flags & (ts.TypeFlags.Undefined | ts.TypeFlags.Null)) continue
    else return false
  }
  return some
}

function calleeName(call) {
  const e = call.expression
  if (ts.isIdentifier(e)) return e.text
  if (ts.isPropertyAccessExpression(e)) return e.name.text
  return ''
}

function varName(expr, used) {
  let n = 'v'
  let e = expr
  while (ts.isParenthesizedExpression(e) || ts.isNonNullExpression(e) || ts.isAsExpression(e)) e = e.expression
  if (ts.isIdentifier(e)) n = e.text
  else if (ts.isPropertyAccessExpression(e)) n = e.name.text
  else if (ts.isCallExpression(e)) n = calleeName(e) || 'v'
  else if (ts.isElementAccessExpression(e) && ts.isIdentifier(e.expression)) n = e.expression.text
  if (!/^\w+$/.test(n)) n = 'v'
  let name = n
  let i = 2
  while (used.has(name)) name = `${n}${i++}`
  used.add(name)
  return { name, short: ts.isIdentifier(e) && e.text === name && e === expr }
}

const keys = new Map()
let total = 0

function processFile(sf) {
  const text = sf.text
  const edits = new Map() // node → () => string
  const removed = new Set()
  let usesTr = false
  let usesLocale = false
  const file = path.relative(ROOT, sf.fileName)
  const addKey = (k) => {
    if (!keys.has(k)) keys.set(k, new Set())
    keys.get(k).add(file)
    total++
  }

  const render = (node, from) => {
    if (removed.has(node)) return ''
    if (edits.has(node)) return edits.get(node)()
    let pos = from ?? (ts.isJsxText(node) ? node.pos : node.getStart(sf))
    let out = ''
    ts.forEachChild(node, (child) => {
      const cs = ts.isJsxText(child) ? child.pos : child.getStart(sf)
      if (cs < pos) return
      out += text.slice(pos, cs) + render(child)
      pos = child.end
    })
    return out + text.slice(pos, node.end)
  }

  const inside = (node, pred) => {
    for (let p = node.parent; p; p = p.parent) if (pred(p)) return p
    return null
  }

  const skipLiteral = (node) => {
    const p = node.parent
    if (!p) return true
    if (ts.isImportDeclaration(p) || ts.isExportDeclaration(p) || ts.isExternalModuleReference(p)) return true
    if (ts.isLiteralTypeNode(p)) return true
    if ((ts.isPropertyAssignment(p) || ts.isPropertyDeclaration(p) || ts.isMethodDeclaration(p)) && p.name === node) return true
    if (ts.isPropertyAssignment(p) && p.initializer === node && ts.isIdentifier(p.name) && SKIP_PROPS.has(p.name.text)) return true
    if (ts.isElementAccessExpression(p) && p.argumentExpression === node) return true
    if (ts.isCaseClause(p)) return true
    if (ts.isBinaryExpression(p) && [ts.SyntaxKind.EqualsEqualsEqualsToken, ts.SyntaxKind.ExclamationEqualsEqualsToken, ts.SyntaxKind.EqualsEqualsToken, ts.SyntaxKind.ExclamationEqualsToken, ts.SyntaxKind.InKeyword].includes(p.operatorToken.kind)) return true
    if (ts.isEnumMember(p)) return true
    if (ts.isTaggedTemplateExpression(p)) return true
    if (ts.isJsxAttribute(p)) return true // traité à part
    const call = inside(node, (a) => ts.isCallExpression(a) || ts.isNewExpression(a))
    if (call) {
      const name = calleeName(call)
      if (name === 'tr') return true
      // seulement l'appel le plus proche : cn('…') oui, setState(['…']) non
      if (SKIP_CALLS.has(name) && !TEXT_CALLS.has(name)) {
        let direct = true
        for (let a = node.parent; a && a !== call; a = a.parent) if (ts.isCallExpression(a) || ts.isArrowFunction(a) || ts.isFunctionExpression(a)) direct = false
        if (direct) return true
      }
    }
    const attr = inside(node, ts.isJsxAttribute)
    if (attr) {
      const an = attr.name.getText(sf)
      if (SKIP_ATTRS.has(an) || an.startsWith('data-')) return true
    }
    const ctx = checker.getContextualType(node)
    if (ctx && isLiteralish(ctx)) return true
    return false
  }

  const wrapTemplate = (node) => {
    const used = new Set()
    let key = node.head.text
    const vars = []
    for (const span of node.templateSpans) {
      const { name, short } = varName(span.expression, used)
      key += `{${name}}` + span.literal.text
      vars.push(short ? name : `${name}: ${render(span.expression)}`)
    }
    return { key, vars }
  }

  const visit = (node) => {
    // suites de texte JSX, avec leurs {valeurs}
    if (ts.isJsxElement(node) || ts.isJsxFragment(node)) {
      const kids = node.children
      let i = 0
      while (i < kids.length) {
        const run = []
        while (i < kids.length) {
          const k = kids[i]
          if (ts.isJsxText(k)) run.push({ k, kind: 'text' })
          else if (ts.isJsxExpression(k) && k.expression && (ts.isStringLiteral(k.expression) || ts.isNoSubstitutionTemplateLiteral(k.expression)) && !LETTERS2.test(k.expression.text)) run.push({ k, kind: 'lit' })
          else if (ts.isJsxExpression(k) && k.expression && textTyped(k.expression) && !(ts.isStringLiteral(k.expression) || ts.isNoSubstitutionTemplateLiteral(k.expression))) run.push({ k, kind: 'expr' })
          else break
          i++
        }
        if (!run.length) {
          i++
          continue
        }
        const hasText = run.some((r) => r.kind === 'text' && LETTERS2.test(decode(r.k.text)))
        if (!hasText) continue
        const used = new Set()
        let key = ''
        const vars = []
        const exprs = []
        for (const r of run) {
          if (r.kind === 'text') key += decode(jsxNormalize(r.k.text))
          else if (r.kind === 'lit') key += r.k.expression.text
          else {
            const { name, short } = varName(r.k.expression, used)
            key += `{${name}}`
            exprs.push(r.k.expression)
            vars.push({ name, short, expr: r.k.expression })
          }
        }
        const lead = /^\s/.test(key) && run.length < kids.length && run[0].k !== kids[0] ? "{' '}" : ''
        const trail = /\s$/.test(key) && run.at(-1).k !== kids.at(-1) ? "{' '}" : ''
        const body = key.trim().replace(/\s+/g, (s) => (s.includes(' ') ? s : ' '))
        if (!body) continue
        // une {valeur} seule, sans texte autour, reste telle quelle
        if (/^\{\w+\}$/.test(body)) continue
        addKey(body)
        usesTr = true
        const first = run[0].k
        run.slice(1).forEach((r) => removed.add(r.k))
        edits.set(first, () => {
          const v = vars.map((x) => (x.short ? x.name : `${x.name}: ${render(x.expr)}`))
          const call = v.length ? `tr(${q(body)}, { ${v.join(', ')} })` : `tr(${q(body)})`
          return `${lead}{${call}}${trail}`
        })
        exprs.forEach((e) => ts.forEachChild(e, visit))
        exprs.forEach((e) => visit(e))
      }
      ts.forEachChild(node, (c) => {
        if (!ts.isJsxText(c) && !(ts.isJsxExpression(c) && removed.has(c))) visit(c)
      })
      return
    }
    if (ts.isJsxAttribute(node) && node.initializer && ts.isStringLiteral(node.initializer)) {
      const an = node.name.getText(sf)
      const v = node.initializer.text
      const loose = DISPLAY.has(an) && LETTERS2.test(v) && !sampleLike(v) && !PRODUCTS.has(v.trim())
      const ctx = checker.getContextualType(node.initializer)
      const technical = ctx && isLiteralish(ctx)
      if (!technical && !SKIP_ATTRS.has(an) && !an.startsWith('data-') && (looksLikeText(v) || loose)) {
        addKey(v)
        usesTr = true
        edits.set(node.initializer, () => `{tr(${q(v)})}`)
      }
      return
    }
    if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) {
      if (node.text === 'fr-FR' && !inside(node, (a) => ts.isCallExpression(a) && calleeName(a) === 'tr')) {
        if (!ts.isLiteralTypeNode(node.parent) && !ts.isCaseClause(node.parent)) {
          usesLocale = true
          edits.set(node, () => 'locale()')
        }
        return
      }
      const call = node.parent && ts.isCallExpression(node.parent) ? node.parent : null
      const forced = call && TEXT_CALLS.has(calleeName(call)) && LETTERS2.test(node.text) && (/\s/.test(node.text.trim()) || looksLikeText(node.text))
      const prop = node.parent && ts.isPropertyAssignment(node.parent) && node.parent.initializer === node && ts.isIdentifier(node.parent.name) ? node.parent.name.text : ''
      const attr = node.parent && ts.isJsxExpression(node.parent) && node.parent.parent && ts.isJsxAttribute(node.parent.parent) ? node.parent.parent.name.getText(sf) : ''
      const constObj = node.parent && ts.isPropertyAssignment(node.parent) && ts.isObjectLiteralExpression(node.parent.parent) && node.parent.parent.parent && ts.isAsExpression(node.parent.parent.parent)
      const loose = !constObj && (DISPLAY.has(prop) || DISPLAY.has(attr)) && LETTERS2.test(node.text) && !sampleLike(node.text) && !PRODUCTS.has(node.text.trim())
      if ((forced || loose || looksLikeText(node.text)) && !skipLiteral(node)) {
        addKey(node.text)
        usesTr = true
        edits.set(node, () => `tr(${q(node.text)})`)
      }
      return
    }
    if (ts.isTemplateExpression(node)) {
      const stat = node.head.text + node.templateSpans.map((s) => ' ' + s.literal.text).join('')
      const call = node.parent && ts.isCallExpression(node.parent) ? node.parent : null
      const forced = call && TEXT_CALLS.has(calleeName(call)) && LETTERS2.test(stat) && (/\s/.test(stat.trim()) || looksLikeText(stat))
      if ((forced || looksLikeText(stat)) && !skipLiteral(node)) {
        const { key } = wrapTemplate(node)
        addKey(key)
        usesTr = true
        edits.set(node, () => {
          const { key: k, vars } = wrapTemplate(node)
          return `tr(${q(k)}, { ${vars.join(', ')} })`
        })
        node.templateSpans.forEach((s) => visit(s.expression))
        return
      }
    }
    ts.forEachChild(node, visit)
  }
  visit(sf)
  if (!edits.size) return 0
  let out = render(sf, 0)
  const names = [usesTr && 'tr', usesLocale && 'locale'].filter(Boolean)
  const existing = out.match(/^import \{([^}]*)\} from '([^']*\/i18n|\.\/i18n)'\n/m)
  let rel = path.relative(path.dirname(sf.fileName), I18N).replace(/\.ts$/, '')
  if (!rel.startsWith('.')) rel = './' + rel
  if (existing) {
    const have = existing[1].split(',').map((s) => s.trim()).filter(Boolean)
    const all = [...new Set([...have, ...names])].sort()
    out = out.replace(existing[0], `import { ${all.join(', ')} } from '${existing[2]}'\n`)
  } else {
    const imports = [...out.matchAll(/^import [\s\S]*? from '[^']+'\n/gm)]
    const line = `import { ${names.join(', ')} } from '${rel}'\n`
    if (imports.length) {
      const last = imports.at(-1)
      const at = last.index + last[0].length
      out = out.slice(0, at) + line + out.slice(at)
    } else out = line + out
  }
  if (!DRY) fs.writeFileSync(sf.fileName, out)
  return edits.size
}

let files = 0
for (const sf of program.getSourceFiles()) {
  const f = sf.fileName
  if (!f.startsWith(SRC) || f.includes('node_modules')) continue
  if (/\.test\.tsx?$/.test(f) || f === I18N || f.includes(`${path.sep}locales${path.sep}`) || f.endsWith('.d.ts')) continue
  if (only && !f.includes(only)) continue
  if (processFile(sf)) files++
}
console.log(`${files} fichiers, ${total} textes, ${keys.size} clés distinctes${DRY ? ' (essai)' : ''}`)
if (keysOut) fs.writeFileSync(keysOut, JSON.stringify(Object.fromEntries([...keys].map(([k, v]) => [k, [...v]])), null, 1))
