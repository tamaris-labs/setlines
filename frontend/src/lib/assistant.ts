/**
 * Assistants (lot L10) : préréglages, mise en forme des réponses, historique, visite guidée.
 * Module pur, testé sans navigateur. L'historique ne vit que dans l'onglet de la personne : il
 * n'est ni conservé par le serveur ni partagé.
 */
import type { AssistantKind, AssistantTurn, FindingLevel } from '../api'
import type { Page, Route } from './router'
import { tr } from './i18n'

export interface Preset {
  kind: AssistantKind
  label: string
  /** Question proposée ; la personne la complète */
  prompt: string
  /** Le préréglage porte sur un projet : le projet ouvert sert de contexte */
  project?: boolean
}

export const presets: Preset[] = [
  { kind: 'general', label: tr('Question'), prompt: '' },
  { kind: 'weekly', label: tr('Synthèse de la semaine'), prompt: tr('Rédige la synthèse de la semaine de mes projets.') },
  { kind: 'projection', label: tr('Projection'), prompt: tr('Va-t-on tenir la date de fin ? Explique la projection.'), project: true },
  { kind: 'vendor_reminder', label: tr('Relance prestataire'), prompt: tr('Rédige une relance au prestataire sur les tâches en retard.'), project: true },
  { kind: 'minutes', label: tr('Compte rendu'), prompt: tr('Rédige le compte rendu de la dernière séance.'), project: true },
]

const toolLabels: Record<string, string> = {
  list_projects: tr('Liste des projets'),
  portfolio_summary: tr('Synthèse du portefeuille'),
  get_project: tr('Fiche projet'),
  get_plan: tr('Planning'),
  get_multiyear_plan: tr('Plan pluriannuel'),
  get_meetings: tr('Instances et actions'),
  my_work: tr('Mes actions et séances'),
  get_agile: tr('Sprints et backlog'),
  get_arbitrations: tr('Arbitrages'),
  get_peak: tr('Arbitrage'),
  get_projection: tr('Projection'),
  get_budget: tr('Budget et achats'),
  get_discussion: tr('Échanges et documents'),
  propose_action: tr('Action proposée'),
  search_help: tr('Aide'),
  search_exchanges: tr('Recherche dans les échanges'),
  read_document: tr('Document lu'),
  find_by_code: tr('Code'),
  search_referentiel: tr('Référentiel de l’expert'),
}

/** Sources lues, sans doublon, dans l'ordre : « Liste des projets · Planning ». Un outil sans
 * libellé n'est pas affiché : jamais de nom interne à l'écran (tests/test_ai_tool_labels.py). */
export function sourcesOf(tools: string[]): string[] {
  const out: string[] = []
  for (const t of tools) {
    if (t.startsWith('propose_')) continue // une proposition s'affiche en carte, pas en lecture
    const label = toolLabels[t]
    if (label && !out.includes(label)) out.push(label)
  }
  return out
}

const pageLabels: Partial<Record<Page, string>> = {
  dashboard: tr('Tableau de bord'),
  portfolio: tr('Projets'),
  map: tr('Panorama'),
  lineup: tr('Demandes'),
  request: tr('une demande'),
  meeting: tr('une séance (instance)'),
  project: tr('Fiche projet'),
  'project-plan': tr('Planning d’un projet'),
  'project-board': tr('Kanban d’un projet'),
  'project-agile': tr('Sprints et backlog d’un projet'),
  'project-lots': tr('Lots et tâches d’un projet par phases (cycle en V)'),
  planning: tr('Planning'),
  peak: tr('Arbitrage'),
  quality: tr('Qualité des données'),
}

/**
 * Une question proposée selon l'écran ouvert (lot AC, rc.21 ; décision du 3 novembre : « 1
 * question suivant l'écran et 1 sur le planning »). Sur le planning d'un projet, le serveur joint
 * à la question le résumé de ce planning, lu avec les droits de la personne.
 */
const screenQuestions: Partial<Record<Page, string>> = {
  dashboard: tr('Qu’est-ce qui demande mon attention aujourd’hui ?'),
  portfolio: tr('Quels projets sont en grosse mer, et pourquoi ?'),
  map: tr('Où sont les projets en retard ou en dépassement ?'),
  lineup: tr('Quelles demandes attendent une décision, et depuis quand ?'),
  request: tr('Cette demande est-elle prête à être arbitrée ?'),
  meeting: tr('Quelles actions de cette séance sont en retard ?'),
  project: tr('Qu’est-ce qui bloque sur ce projet ?'),
  'project-plan': tr('Quel est le chemin critique de ce planning, et quelles tâches menacent la date de fin ?'),
  'project-lots': tr('Quel est le chemin critique de ce planning, et quelles tâches menacent la date de fin ?'),
  'project-board': tr('Quelles cartes sont bloquées ou restent trop longtemps dans une colonne ?'),
  'project-agile': tr('Le sprint en cours tiendra-t-il son objectif ?'),
  planning: tr('Quelles échéances dans les quinze jours ?'),
  peak: tr('Quels projets dépassent la capacité des équipes, et lesquels décaler ?'),
  quality: tr('Quelles données corriger en premier ?'),
  agenda: tr('Quelles séances et échéances m’attendent cette semaine ?'),
}

export function screenQuestion(route: Route): string | null {
  return screenQuestions[route.page] ?? null
}

/** L'écran ouvert, par son identifiant : le serveur y reconnaît un planning. */
export function viewOf(route: Route): Page {
  return route.page
}

export function pageLabel(route: Route): string | null {
  return pageLabels[route.page] ?? null
}

/** Projet ouvert à l'écran, quand la page en montre un. */
export function projectOf(route: Route): string | null {
  return route.id && route.page.startsWith('project') ? route.id : null
}

/** Ajoute un tour et garde les derniers échanges (le serveur n'en lit pas plus). */
export function pushTurn(history: AssistantTurn[], turn: AssistantTurn, max = 12): AssistantTurn[] {
  return [...history, turn].slice(-max)
}

// --- Mise en forme d'une réponse (sans HTML : le texte du modèle n'est jamais injecté) ---

/** `href` : lien vers un écran de Setlines (« #/… ») seulement ; tout autre lien reste du texte */
export type Inline = { text: string; strong?: boolean; em?: boolean; href?: string }
export type Block =
  | { kind: 'heading'; parts: Inline[] }
  | { kind: 'paragraph'; parts: Inline[] }
  | { kind: 'list'; items: Inline[][] }
  | { kind: 'table'; head: Inline[][]; rows: Inline[][][] }

export function inline(text: string): Inline[] {
  const out: Inline[] = []
  // Gras ; italique (#307 : *mot* ou _mot_, jamais au milieu d'un mot ni autour d'une espace) ;
  // lien vers un écran de Setlines (0.1.2, expert « Setlines ») : [Ouvrir](#/parametrage)
  const re =
    /\*\*(.+?)\*\*|(?<![\p{L}\d*])\*(?![\s*])([^*\n]+?)(?<!\s)\*(?![\p{L}\d*])|(?<![\p{L}\d_])_(?![\s_])([^_\n]+?)(?<!\s)_(?![\p{L}\d_])|\[([^\]\n]{1,120})\]\((#\/[\w\-/?=&.%]{0,200})\)/gu
  let last = 0
  for (const m of text.matchAll(re)) {
    if (m.index > last) out.push({ text: text.slice(last, m.index) })
    if (m[1] !== undefined) out.push({ text: m[1], strong: true })
    else if (m[2] !== undefined || m[3] !== undefined) out.push({ text: (m[2] ?? m[3])!, em: true })
    else out.push({ text: m[4], href: m[5] })
    last = m.index + m[0].length
  }
  if (last < text.length) out.push({ text: text.slice(last) })
  return out.length ? out : [{ text: '' }]
}

export function blocks(text: string): Block[] {
  const out: Block[] = []
  let para: string[] = []
  const flush = () => {
    if (para.length) out.push({ kind: 'paragraph', parts: inline(para.join(' ')) })
    para = []
  }
  const cells = (line: string) =>
    line
      .replace(/^\|/, '')
      .replace(/\|$/, '')
      .split('|')
      .map((c) => inline(c.trim()))
  for (const raw of text.replace(/\r/g, '').split('\n')) {
    const line = raw.trim()
    if (!line) {
      flush()
      continue
    }
    // Tableau Markdown : « | a | b | », la ligne de séparation « |---|---| » est ignorée
    if (line.startsWith('|') && line.indexOf('|', 1) > 0) {
      flush()
      if (/^\|[\s:|-]+\|?$/.test(line)) continue
      const prev = out[out.length - 1]
      if (prev?.kind === 'table') prev.rows.push(cells(line))
      else out.push({ kind: 'table', head: cells(line), rows: [] })
      continue
    }
    const heading = /^#{1,4}\s+(.*)$/.exec(line)
    const bullet = /^(?:[-*•]|\d+[.)])\s+(.*)$/.exec(line)
    if (heading) {
      flush()
      out.push({ kind: 'heading', parts: inline(heading[1]) })
    } else if (bullet) {
      flush()
      const prev = out[out.length - 1]
      if (prev?.kind === 'list') prev.items.push(inline(bullet[1]))
      else out.push({ kind: 'list', items: [inline(bullet[1])] })
    } else {
      para.push(line)
    }
  }
  flush()
  return out
}

// --- Experts (rc.14) : questions d'exemple, celles du scénario de démonstration ---

export const expertExamples: Record<string, string[]> = {
  dsi: [tr('Quels projets dérapent cette semaine, et pourquoi ?'), tr('Fais un audit financier du portefeuille numérique.'), tr('Compare deux projets qui se disputent la même équipe : lequel passer en premier ?')],
  dgs: [tr('Rédige une note d’une page aux élus sur l’état du portefeuille.'), tr('Quels engagements du plan de mandat sont menacés ?'), tr('Quelles décisions attendent le prochain comité de direction ?')],
  'chef-de-projet': [tr('Prépare l’ordre du jour et l’état du prochain Copil de ce projet.'), tr('Qu’est-ce qui menace la prochaine échéance, et quels leviers ?'), tr('Rédige une relance au prestataire sur ses tâches en retard.')],
  reseau: [tr('Quels prérequis réseau manquent au planning de ce projet ?'), tr('Prépare les questions à poser avant un déploiement Wi-Fi.')],
  electricite: [tr('Quelles questions électriques poser avant de créer une salle serveur ?'), tr('Quels jalons prévoir pour un raccordement ?')],
  rssi: [tr('Quels risques de sécurité remonter au prochain Copil ?'), tr('Que faut-il préparer pour une homologation de ce projet ?')],
  'commande-publique': [tr('Quels marchés du portefeuille risquent d’atteindre leur maximum ?'), tr('Quelles questions poser avant un avenant ?')],
  dpo: [tr('Ce projet demande-t-il une analyse d’impact ?'), tr('Que vérifier auprès d’un prestataire qui héberge nos données ?')],
  finances: [tr('Fais le point sur l’écart entre prévu, engagé et facturé.'), tr('Quel est l’effet de ce projet sur le fonctionnement ?')],
  'conduite-du-changement': [tr('Quelles équipes ce projet touche-t-il le plus ?'), tr('Prépare un plan de formation simple pour ce déploiement.')],
  'pmo-entreprise': [tr('Quels projets clients menacent leur marge ou leur jalon contractuel ?'), tr('Que reporter pour tenir la capacité de chaque business unit ?')],
  'directeur-financier': [tr('Quelle marge à terminaison pour les projets clients en alerte ?'), tr('Fais le point CAPEX et OPEX du portefeuille, en hors taxes.')],
}

// --- Volet de rendu (rc.14) : une réponse longue ou structurée s'ouvre en document ---

/** Une réponse mérite d'être ouverte en document : titre, tableau, ou texte long. */
export function isDocument(text: string): boolean {
  return blocks(text).some((b) => b.kind === 'heading' || b.kind === 'table') || text.length > 900
}

/** Titre du document : son premier titre, sinon le début de la question. */
export function documentTitle(text: string, question: string): string {
  const heading = blocks(text).find((b) => b.kind === 'heading')
  const title = heading && 'parts' in heading ? heading.parts.map((p) => p.text).join('') : question
  return title.replace(/\s+/g, ' ').trim().slice(0, 80) || tr('Document')
}

/** Nom de fichier sûr : « Note aux élus — portail » → « note-aux-elus-portail ». */
export function fileStem(title: string): string {
  const stem = title
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
    .slice(0, 60)
  return stem || 'document'
}

const escapeHtml = (s: string) => s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!)
const htmlInline = (parts: Inline[]) => parts.map((p) => (p.strong ? `<strong>${escapeHtml(p.text)}</strong>` : escapeHtml(p.text))).join('')

/** HTML échappé pour l'impression : le texte du modèle n'est jamais injecté tel quel. */
export function printableHtml(title: string, text: string): string {
  const body = blocks(text)
    .map((b) => {
      if (b.kind === 'heading') return `<h2>${htmlInline(b.parts)}</h2>`
      if (b.kind === 'list') return `<ul>${b.items.map((i) => `<li>${htmlInline(i)}</li>`).join('')}</ul>`
      if (b.kind === 'table')
        return `<table><thead><tr>${b.head.map((c) => `<th>${htmlInline(c)}</th>`).join('')}</tr></thead><tbody>${b.rows
          .map((r) => `<tr>${r.map((c) => `<td>${htmlInline(c)}</td>`).join('')}</tr>`)
          .join('')}</tbody></table>`
      return `<p>${htmlInline(b.parts)}</p>`
    })
    .join('\n')
  return `<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>${escapeHtml(title)}</title><style>body{font:11pt/1.5 system-ui,sans-serif;margin:2cm}h1{font-size:16pt}h2{font-size:13pt;margin-top:1.2em}table{border-collapse:collapse;width:100%}th,td{border:1px solid;padding:4px 6px;text-align:left;vertical-align:top}</style></head><body><h1>${escapeHtml(title)}</h1>\n${body}</body></html>`
}

// --- Qualité des données ---

export const levelLabel: Record<FindingLevel, string> = { error: tr('À corriger'), warning: tr('À vérifier'), info: tr('À savoir') }
export const levelTone: Record<FindingLevel, 'rough' | 'swell' | 'neutral'> = { error: 'rough', warning: 'swell', info: 'neutral' }

export function scoreTone(score: number): 'calm' | 'swell' | 'rough' {
  return score >= 80 ? 'calm' : score >= 50 ? 'swell' : 'rough'
}

// --- Visite guidée ---

export interface TourStep {
  /** Élément ciblé : attribut data-tour ; absent, l'étape s'affiche au centre */
  target?: string
  title: string
  body: string
}

export function tourSteps(profile: {
  isMember: boolean
  isAdmin: boolean
  canArbitrate: boolean
  ai: boolean
  /** Entrées du menu de la personne (lib/nav) : titres alignés sur le menu, étapes sans cible retirées */
  menu?: { id: string; title: string }[]
}): TourStep[] {
  const steps: TourStep[] = [
    { title: tr('Bienvenue dans Setlines'), body: tr('Une minute pour faire le tour. Vous pourrez relancer cette visite depuis l’Aide.') },
    { target: 'nav-dashboard', title: tr('Tableau de bord'), body: tr('Vos projets, vos prochaines échéances, vos actions : le point de départ de la journée.') },
    { target: 'nav-map', title: tr('Panorama'), body: tr('Le portefeuille en carte : la surface dit le poids d’un projet, la couleur son état. Tableau et sites à côté.') },
    { target: 'nav-portfolio', title: tr('Projets'), body: tr('Tous les projets que vous pouvez voir, avec leur météo : calme, houle ou grosse mer.') },
    { target: 'nav-planning', title: tr('Planning'), body: tr('Les Gantt des projets : qui peut modifier glisse une barre pour replanifier, les suites se décalent seules.') },
  ]
  if (profile.isMember) steps.push({ target: 'nav-lineup', title: tr('Demandes'), body: tr('Une idée, un besoin : déposez-le ici, il sera instruit et priorisé.') })
  if (profile.canArbitrate) steps.push({ target: 'nav-peak', title: tr('Arbitrage'), body: tr('Simulez un rang, une suspension, une demande : la charge des équipes et les dates bougent.') })
  // Sans Panorama au menu (taille Équipe, 0.2.1, E1) : ni directions ni portefeuilles à régler
  const small = Boolean(profile.menu && !profile.menu.some((m) => m.id === 'map'))
  if (profile.isAdmin) steps.push({ target: 'nav-setup', title: tr('Réglages'), body: small ? tr('L’équipe, les types de projet, les modules à ouvrir quand l’équipe grandit, et le choix de l’IA.') : tr('Directions, portefeuilles, équipes et capacités, types, thèmes, et le choix de l’IA.') })
  steps.push({ target: 'palette', title: tr('Ctrl + K'), body: tr('Ouvre n’importe quel projet ou écran au clavier.') })
  const menu = profile.menu
  if (menu) {
    const titles = new Map(menu.map((m) => [`nav-${m.id}`, m.title]))
    const kept = steps.filter((st) => !st.target?.startsWith('nav-') || titles.has(st.target))
    steps.splice(0, steps.length, ...kept.map((st) => (st.target && titles.has(st.target) ? { ...st, title: titles.get(st.target)! } : st)))
  }
  steps.push(
    profile.ai
      ? { target: 'assistant', title: tr('L’assistant'), body: tr('Posez une question sur vos projets, faites rédiger une relance ou une synthèse. Il ne voit que ce que vous voyez.') }
      : { target: 'nav-help', title: tr('Aide'), body: tr('Articles courts, premiers pas et vérification de vos données.') },
  )
  return steps
}

// --- Choix de l'expert (rc.17) ---

const foldText = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()

/** Experts qui répondent à tous les mots cherchés ; ceux dont le nom correspond passent devant. */
export function matchExperts<T extends { name: string; description: string }>(experts: T[], query: string): T[] {
  const words = foldText(query).split(/\s+/).filter(Boolean)
  if (words.length === 0) return experts
  const hits = experts.filter((e) => {
    const text = foldText(`${e.name} ${e.description}`)
    return words.every((w) => text.includes(w))
  })
  const inName = (e: T) => words.every((w) => foldText(e.name).includes(w))
  return [...hits.filter(inName), ...hits.filter((e) => !inName(e))]
}
