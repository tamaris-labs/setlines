import { tr } from './i18n'
/**
 * Tableau de bord composable (lot EI, rc.12) : ordre et filtrage des cartes, sans interface.
 *
 * Composer ne donne accès à rien : le choix ne liste que les cartes que la personne peut déjà
 * voir (profil, modules, compte), et la disposition ne fait que masquer et ranger. Une carte
 * garde sa règle d'apparition (vide, elle reste absente). Les clés sont la liste fermée que le
 * serveur valide (`backend/app/organisation/dashboard_layout.py`).
 */

export const CARD_KEYS = [
  'counts',
  'my_work',
  'my_week',
  'onboarding',
  'watch',
  'top_risks',
  'my_arbitrations',
  'pending_arbitrations',
  'meetings',
  'deadlines',
  'my_projects',
  'risk_matrix',
  'benefits',
  'team_load',
  'my_load',
  'team_overload',
  'time_to_validate',
] as const

/** Cartes au choix (0.4.3) : masquées tant que la personne ne les a pas ajoutées */
export const OPT_IN: ReadonlySet<CardKey> = new Set<CardKey>(['my_load', 'team_overload', 'time_to_validate'])

export type CardKey = (typeof CARD_KEYS)[number]

/** Disposition enregistrée : ordre choisi et cartes masquées. `null` : celle du profil. */
export interface DashboardLayout {
  order: string[]
  hidden: string[]
}

export const CARD_LABELS: Record<CardKey, { title: string; hint: string }> = {
  counts: { title: tr('Compteurs'), hint: tr('Mes projets ou projets en cours, grosse mer, houle, dates menacées') },
  my_work: { title: tr('Mon travail'), hint: tr('Tâches, stories et actions qui vous sont confiées') },
  my_week: { title: tr('Ma semaine'), hint: tr('Temps passés de la semaine') },
  onboarding: { title: tr('Premiers pas'), hint: tr('Étapes de prise en main restantes') },
  watch: { title: tr('À surveiller'), hint: tr('Grosse mer, houle, date protégée menacée, sans nouvelles') },
  top_risks: { title: tr('Risques les plus critiques'), hint: tr('Risques ouverts de votre périmètre') },
  my_arbitrations: { title: tr('Arbitrages à rendre'), hint: tr('Décisions qu\'on attend de vous') },
  pending_arbitrations: { title: tr('Arbitrages en attente'), hint: tr('Décisions demandées dans votre périmètre') },
  meetings: { title: tr('Mes prochaines séances'), hint: tr('Copil, Coproj et points où vous êtes invité') },
  deadlines: { title: tr('Prochaines échéances'), hint: tr('Jalons à venir') },
  my_projects: { title: tr('Mes projets'), hint: tr('Ceux où vous avez un rôle') },
  risk_matrix: { title: tr('Matrice des risques'), hint: tr('Risques du portefeuille, du plus critique au moins critique') },
  benefits: { title: tr('Bénéfices des projets clos'), hint: tr('Bénéfices attendus et constatés, retour sur investissement') },
  team_load: { title: tr('Charge demandée'), hint: tr('Charge des équipes aux dates prévues, six prochains mois, réserve déduite') },
  my_load: { title: tr('Ma charge'), hint: tr('Ma charge sur six mois, quotité et absences déduites') },
  team_overload: { title: tr('Équipes en surcharge'), hint: tr('Équipes au-delà de 100 % dans les six prochains mois') },
  time_to_validate: { title: tr('Temps à valider'), hint: tr('Semaines envoyées sur vos projets à temps validés') },
}

/** Ce qui décide qu'une carte peut paraître, indépendamment de son contenu du moment. */
export interface CardRights {
  profile: string
  isMember: boolean
  blocks: { myWork: boolean; myWeek: boolean; teamLoad: boolean; teamOverload: boolean }
  /** Le serveur donne les récifs les plus critiques (direction et pilotes) */
  topRisks: boolean
  /** Le serveur donne les arbitrages en attente du périmètre (direction et pilotes) */
  pendingArbitrations: boolean
  /** Le serveur donne la charge des équipes (arbitrage de capacité) */
  teams: boolean
}

const TEAM_PROFILES = ['contributor', 'guest', 'vendor']

/** La matrice des risques du portefeuille : membres de direction, pilotes et lecteurs. */
export function showsRiskMatrix(r: Pick<CardRights, 'profile' | 'isMember'>): boolean {
  return r.isMember && ['direction', 'pilot', 'reader'].includes(r.profile)
}

/** Cartes que la personne peut voir, dans l'ordre par défaut : les seules qu'elle compose. */
export function eligibleCards(r: CardRights): CardKey[] {
  const can: Record<CardKey, boolean> = {
    counts: !TEAM_PROFILES.includes(r.profile),
    my_work: r.blocks.myWork,
    my_week: r.blocks.myWeek,
    onboarding: true,
    watch: !TEAM_PROFILES.includes(r.profile),
    // Un seul bloc de risques : la matrice quand elle est là, les récifs les plus critiques sinon
    top_risks: r.topRisks && !showsRiskMatrix(r),
    my_arbitrations: r.isMember,
    pending_arbitrations: r.pendingArbitrations,
    meetings: r.isMember,
    deadlines: true,
    my_projects: true,
    risk_matrix: showsRiskMatrix(r),
    benefits: r.isMember && ['direction', 'pilot', 'manager', 'reader'].includes(r.profile),
    team_load: r.teams && r.blocks.teamLoad,
    my_load: r.isMember,
    team_overload: r.teams && r.blocks.teamOverload,
    time_to_validate: r.isMember && r.blocks.myWeek && !TEAM_PROFILES.includes(r.profile),
  }
  const keys = CARD_KEYS.filter((k) => can[k])
  // Responsable d'équipe (audit visuel 0.1.11) : la charge de ses équipes juste après son travail
  if (r.profile === 'manager' && keys.includes('team_load')) {
    const rest: CardKey[] = keys.filter((k) => k !== 'team_load')
    const after = ['my_week', 'my_work', 'counts'].map((k) => rest.indexOf(k as CardKey)).find((i) => i >= 0) ?? -1
    rest.splice(after + 1, 0, 'team_load')
    return rest
  }
  return keys
}

export interface ArrangedCard {
  key: CardKey
  visible: boolean
}

/**
 * Cartes rangées selon la disposition : celles qu'elle ordonne d'abord à leur rang, puis celles
 * qu'elle ne connaît pas (carte ajoutée depuis, ou devenue visible) juste après la carte qui les
 * précède dans l'ordre par défaut. Une clé inconnue ou non permise est ignorée.
 */
export function arrange(eligible: readonly CardKey[], layout: DashboardLayout | null | undefined): ArrangedCard[] {
  const allowed = new Set(eligible)
  const hidden = new Set(layout?.hidden ?? [])
  const out: CardKey[] = []
  for (const k of layout?.order ?? []) {
    if (allowed.has(k as CardKey) && !out.includes(k as CardKey)) out.push(k as CardKey)
  }
  // L'ordre par défaut est celui des cartes permises, qui dépend du profil (charge des équipes
  // du responsable), pas l'ordre général des clés
  const defaults = [...eligible]
  defaults.forEach((k, i) => {
    if (out.includes(k)) return
    const before = defaults.slice(0, i).reverse().find((p) => out.includes(p))
    out.splice(before ? out.indexOf(before) + 1 : 0, 0, k)
  })
  // Une carte au choix ne paraît qu'une fois ajoutée, donc rangée par une disposition enregistrée
  const placed = new Set(layout?.order ?? [])
  return out.map((key) => ({ key, visible: !hidden.has(key) && (!OPT_IN.has(key) || placed.has(key)) }))
}

/** Clés à afficher, dans l'ordre. */
export function visibleCards(eligible: readonly CardKey[], layout: DashboardLayout | null | undefined): CardKey[] {
  return arrange(eligible, layout)
    .filter((c) => c.visible)
    .map((c) => c.key)
}

/** Monter (−1) ou descendre (+1) une carte ; sans effet aux bords. */
export function move(cards: readonly ArrangedCard[], key: CardKey, delta: -1 | 1): ArrangedCard[] {
  const i = cards.findIndex((c) => c.key === key)
  const j = i + delta
  if (i < 0 || j < 0 || j >= cards.length) return [...cards]
  const out = [...cards]
  ;[out[i], out[j]] = [out[j], out[i]]
  return out
}

/** Déplacer une carte à la place d'une autre (glisser-déposer). */
export function moveTo(cards: readonly ArrangedCard[], key: CardKey, target: CardKey): ArrangedCard[] {
  const from = cards.findIndex((c) => c.key === key)
  const to = cards.findIndex((c) => c.key === target)
  if (from < 0 || to < 0 || from === to) return [...cards]
  const out = [...cards]
  const [card] = out.splice(from, 1)
  out.splice(to, 0, card)
  return out
}

export function toggle(cards: readonly ArrangedCard[], key: CardKey): ArrangedCard[] {
  return cards.map((c) => (c.key === key ? { ...c, visible: !c.visible } : c))
}

/**
 * Disposition à enregistrer. Les cartes masquées par l'enregistrement précédent mais absentes
 * du choix (module masqué depuis, profil changé) restent masquées : les recomposer ailleurs ne
 * les fait pas réapparaître à l'insu de la personne.
 */
export function toLayout(cards: readonly ArrangedCard[], previous?: DashboardLayout | null): DashboardLayout {
  const shown = new Set(cards.map((c) => c.key as string))
  const kept = (previous?.hidden ?? []).filter((k) => !shown.has(k) && (CARD_KEYS as readonly string[]).includes(k))
  return {
    order: cards.map((c) => c.key),
    hidden: [...cards.filter((c) => !c.visible).map((c) => c.key), ...kept],
  }
}

/** La disposition revient-elle à celle du profil (rien de masqué, ordre par défaut) ? */
export function isDefault(cards: readonly ArrangedCard[]): boolean {
  const keys = cards.map((c) => c.key)
  const defaults = CARD_KEYS.filter((k) => keys.includes(k))
  return cards.every((c) => c.visible !== OPT_IN.has(c.key)) && keys.every((k, i) => k === defaults[i])
}

/**
 * Regroupement par question (rc.14) : le résumé (compteurs) d'abord, puis « Ce qui m'attend »,
 * « Ce qui inquiète », « Mon périmètre », toujours dans cet ordre. L'ordre choisi par la personne
 * s'applique à l'intérieur de chaque groupe ; masquer une carte la retire de son groupe.
 */
const CARD_QUESTION: Record<CardKey, 'summary' | 'waiting' | 'worrying' | 'scope'> = {
  counts: 'summary',
  my_work: 'waiting',
  my_week: 'waiting',
  onboarding: 'waiting',
  my_arbitrations: 'waiting',
  pending_arbitrations: 'waiting',
  meetings: 'waiting',
  deadlines: 'waiting',
  watch: 'worrying',
  top_risks: 'worrying',
  risk_matrix: 'worrying',
  my_projects: 'scope',
  benefits: 'scope',
  team_load: 'scope',
  my_load: 'waiting',
  team_overload: 'worrying',
  time_to_validate: 'waiting',
}

export function groupCards(order: readonly CardKey[]) {
  const pick = (q: (typeof CARD_QUESTION)[CardKey]) => order.filter((k) => CARD_QUESTION[k] === q)
  return { summary: pick('summary'), waiting: pick('waiting'), worrying: pick('worrying'), scope: pick('scope') }
}
