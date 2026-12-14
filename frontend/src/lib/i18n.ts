/**
 * Langue de l'interface (lot PA, rc.20). Le texte français est la clé : `tr('Portefeuille')`.
 * Le français est la source, sans fichier ; l'anglais vient de `locales/en.ts` ; la pseudo-langue
 * (`pseudo`) allonge chaque texte de 40 % pour repérer les coupures (relevé PF).
 *
 * Choix de la langue : `?lang=en` dans l'adresse (le site anglais y mène), sinon le choix gardé
 * dans le navigateur (menu du compte, lien de la page de connexion), sinon la langue du
 * navigateur (0.2.1, L1 : un navigateur anglais arrivait en français), sinon le français. Changer de langue recharge la page : les
 * textes calculés au chargement des modules suivent ainsi la langue, sans crochet React partout.
 * Le dictionnaire anglais n'est chargé que pour l'anglais (`loadLang`, appelé par `main.tsx` avant
 * le reste de l'application).
 */

export type Lang = 'fr' | 'en' | 'pseudo'
export const LANGS: { id: Lang; label: string }[] = [
  { id: 'fr', label: 'Français' },
  { id: 'en', label: 'English' },
]
const KEY = 'setline.lang'
const LOCALES: Record<Lang, string> = { fr: 'fr-FR', en: 'en-GB', pseudo: 'fr-FR' }

function isLang(v: unknown): v is Lang {
  return v === 'fr' || v === 'en' || v === 'pseudo'
}

/** Langue du navigateur : l'anglais pour une langue préférée anglaise, sinon le français. */
export function browserLang(preferred: readonly string[] | undefined): Lang {
  const first = (preferred ?? []).find((l) => /^(fr|en)(-|$)/i.test(l))
  return first && /^en(-|$)/i.test(first) ? 'en' : 'fr'
}

function initialLang(): Lang {
  try {
    const fromUrl = new URLSearchParams(globalThis.location?.search ?? '').get('lang')
    if (isLang(fromUrl)) {
      globalThis.localStorage?.setItem(KEY, fromUrl)
      return fromUrl
    }
    const stored = globalThis.localStorage?.getItem(KEY)
    if (isLang(stored)) return stored
  } catch {
    // stockage indisponible (navigation privée) : langue du navigateur
  }
  // Les tests (jsdom annonce « en-US ») restent en français, langue des textes attendus
  if (import.meta.env?.MODE === 'test') return 'fr'
  const nav = globalThis.navigator
  return browserLang(nav ? (nav.languages?.length ? nav.languages : [nav.language]) : undefined)
}

let current: Lang = initialLang()
if (typeof document !== 'undefined') document.documentElement.lang = current === 'en' ? 'en' : 'fr'

let dict: Record<string, string> = {}

/** Charge le dictionnaire de la langue courante ; à attendre avant d'importer les écrans. */
export async function loadLang() {
  if (current === 'en') {
    const [ui, server] = await Promise.all([import('./locales/en'), import('./locales/en-server')])
    dict = { ...server.EN_SERVER, ...ui.EN }
  }
}

/** Pour les tests : dictionnaire anglais donné directement. */
export function setDictForTests(d: Record<string, string>) {
  dict = d
}

export const lang = () => current
/** Locale des dates et des nombres (« fr-FR », « en-GB »). */
export const locale = () => LOCALES[current]

/** Pour les tests : change la langue sans recharger. */
export function setLangForTests(l: Lang) {
  current = l
}

/** Change la langue, la garde et recharge la page. */
export function chooseLang(l: Lang) {
  try {
    localStorage.setItem(KEY, l)
  } catch {
    // tant pis : la langue ne sera pas gardée
  }
  const url = new URL(location.href)
  url.searchParams.delete('lang')
  location.replace(url.toString())
}

/**
 * Langue du compte (lot LA, rc.21) : une fois connecté, la langue enregistrée dans le compte
 * l'emporte sur celle du navigateur ; `?lang=` et le navigateur servent avant la connexion.
 * La pseudo-langue (relevés) n'est jamais remplacée. Renvoie vrai si la page se recharge.
 */
export function followAccountLang(account: string | null | undefined): boolean {
  if (!isLang(account) || account === 'pseudo' || current === 'pseudo' || account === current) return false
  try {
    localStorage.setItem(KEY, account)
  } catch {
    return false // sans stockage, recharger bouclerait
  }
  const url = new URL(location.href)
  url.searchParams.delete('lang')
  location.replace(url.toString())
  return true
}

type Vars = Record<string, string | number | null | undefined>

function fill(text: string, vars?: Vars): string {
  if (!vars) return text
  return text.replace(/\{(\w+)\}/g, (all, name: string) =>
    name in vars ? String(vars[name] ?? '') : all,
  )
}

const ACCENTS: Record<string, string> = {
  a: 'á', e: 'ë', i: 'ï', o: 'ö', u: 'ü', A: 'Å', E: 'É', I: 'Î', O: 'Ø', U: 'Û', c: 'ç', n: 'ñ',
}

/** Pseudo-langue : accents ajoutés, texte allongé de 40 %, bornes visibles ; les {variables} restent. */
export function pseudo(text: string): string {
  const parts = text.split(/(\{\w+\})/)
  const body = parts
    .map((p) => (/^\{\w+\}$/.test(p) ? p : p.replace(/[aeiouAEIOUcn]/g, (c) => ACCENTS[c] ?? c)))
    .join('')
  const pad = Math.max(1, Math.round(text.replace(/\{\w+\}/g, '').length * 0.4))
  return `⟦${body}${'·'.repeat(pad)}⟧`
}

/**
 * Vocabulaire d'entreprise (audit privé, C30) : dans une organisation du secteur privé, les
 * quelques libellés propres aux collectivités prennent leur équivalent. Le secteur est retenu à
 * la connexion, comme la langue, parce que les menus se construisent au chargement.
 */
const SECTOR_KEY = 'setline.sector'
export const PRIVATE: Record<string, string> = {
  'Achats et marchés': 'Achats et contrats',
  'Plan pluriannuel': 'Plan stratégique',
  'Projets par direction': 'Projets par entité',
  'sur les {total} de la collectivité': 'sur les {total} de l’organisation',
  'Voir toute la collectivité': 'Voir toute l’organisation',
  'Marchés et contrats ({length})': 'Contrats ({length})',
  'Nouveau marché': 'Nouveau contrat',
  'Une commande ne peut pas dépasser le montant maximum de son marché.': 'Une commande ne peut pas dépasser le montant maximum de son contrat.',
  'Titulaires des marchés et des commandes, et entreprises des prestataires invités.': 'Titulaires des contrats et des commandes, et entreprises des prestataires invités.',
  'Lire le plan de mandat ou le plan stratégique': 'Lire le plan stratégique',
  'Jalons du mandat et bilan de mi-mandat': 'Jalons du plan et bilan à mi-parcours',
  'Jours/homme prévus sur les 6 prochains mois (plan d’arbitrage), équipes de toutes les directions.': 'Jours/homme prévus sur les 6 prochains mois (plan d’arbitrage), équipes de toutes les entités.',
  'Quels engagements du plan de mandat sont menacés ?': 'Quels engagements du plan stratégique sont menacés ?',
  'Une personne qui peut lire le projet : pilote, directeur, DGS, élu.': 'Une personne qui peut lire le projet : pilote, directeur, direction générale, client.',
  'Partenaire, AMO, élu, co-financeur : il peut aller jusqu’à Responsable du projet.': 'Partenaire, client, sous-traitant, co-financeur : il peut aller jusqu’à Responsable du projet.',
  'Noms séparés par des virgules (élus, partenaires…)': 'Noms séparés par des virgules (clients, partenaires…)',
  // Nom proposé à un nouveau comité (audit PMO 0.1.18, A7)
  'Jours/homme prévus sur les 6 prochains mois (plan d’arbitrage), par direction qui porte le projet ; projets que vous pouvez lire.': 'Jours/homme prévus sur les 6 prochains mois (plan d’arbitrage), par entité qui porte le projet ; projets que vous pouvez lire.',
  'Comité du numérique': 'Revue de portefeuille',
  'Comité du numérique, comité de direction, revue de portefeuille : plusieurs projets passés en revue à une date, avec leur dossier.': 'Revue de portefeuille, comité de direction, comité client : plusieurs projets passés en revue à une date, avec leur dossier.',
  'Commune de 25 000 habitants. Services techniques (12 agents : voirie, bâtiments), DSI (5), direction de l’éducation…': 'Société d’ingénierie de 120 personnes. Bureau d’études (40), trois agences, direction des systèmes d’information (6)…',
  // Budget pluriannuel d'entreprise (0.5.1) : payé et non mandaté, enveloppe décidée et non votée
  '{year} : {planned} prévus, {committed} engagés, {spent} facturés, {paid} mandatés': '{year} : {planned} prévus, {committed} engagés, {spent} facturés, {paid} payés',
  ', votée le {frDate}': ', décidée le {frDate}',
  '{voted} votés, dont {amount} reportés en {year}': '{voted} prévus, dont {amount} reportés en {year}',
  'Engagé et mandaté : commandes et factures d’investissement des opérations couvertes.': 'Engagé et payé : commandes et factures CAPEX des projets couverts.',
  'Engagé et mandaté : commandes et factures imputées sur une ligne d’investissement de l’opération.': 'Engagé et payé : commandes et factures imputées sur une ligne CAPEX du projet.',
}

function initialPrivate(): boolean {
  try {
    return globalThis.localStorage?.getItem(SECTOR_KEY) === 'private'
  } catch {
    return false
  }
}

let privateSector = initialPrivate()

/** Pour les tests : vocabulaire d'entreprise sans recharger. */
export function setSectorForTests(sector: 'public' | 'private') {
  privateSector = sector === 'private'
}

/** Secteur de l'organisation connectée ; recharge la page s'il change le vocabulaire. */
export function followSector(sector: string | null | undefined): boolean {
  const wanted = sector === 'private'
  if (wanted === privateSector) return false
  try {
    localStorage.setItem(SECTOR_KEY, wanted ? 'private' : 'public')
  } catch {
    return false // sans stockage, recharger bouclerait
  }
  location.reload()
  return true
}

/** Un pourcentage : « 98 % » en français, « 98% » en anglais. */
export function percentText(n: number | string): string {
  return current === 'en' ? `${n}%` : `${n} %`
}

/**
 * Typographie anglaise : pas d'espace avant « : », « ; », « ? », « ! » ni avant « % » après un nombre (les gabarits
 * français les portent : « Calme : {n} », « {n} % »). Appliquée au gabarit anglais avant le
 * remplissage, pour ne pas toucher aux valeurs.
 */
/** « Libellé : » en français, « Label: » en anglais, pour un libellé suivi de sa valeur hors de tr() */
export const labelColon = (label: string) => (current === 'en' ? `${label}: ` : `${label} : `)

export function englishTypography(text: string): string {
  return text.replace(/[ \u00a0\u202f]+([:;?!])/g, '$1').replace(/([\d}])[ \u00a0\u202f]+%/g, '$1%')
}

/** Texte de l'interface dans la langue courante ; `{nom}` est remplacé par `vars.nom`. */
export function tr(text: string, vars?: Vars): string {
  if (privateSector) text = PRIVATE[text] ?? text
  if (current === 'en') return fill(englishTypography(dict[text] ?? text), vars)
  if (current === 'pseudo') return fill(pseudo(text), vars)
  return fill(text, vars)
}

const CAL = {
  fr: {
    short: ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'],
    long: ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'],
    days: ['lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.', 'dim.'],
    daysLong: ['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche'],
  },
  en: {
    short: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'],
    long: ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'],
    days: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'],
    daysLong: ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'],
  },
}
const cal = () => (current === 'en' ? CAL.en : CAL.fr)
/** Mois abrégés (« janv. », « Jan »), du lundi au dimanche pour les jours. */
export const monthsShort = () => cal().short
export const monthsLong = () => cal().long
export const weekdaysShort = () => cal().days
export const weekdaysLong = () => cal().daysLong
/** Jour et mois abrégé selon la langue, en UTC (« 10 août », « 10 Aug ») : graduation du Gantt */
export const dayMonthShort = (date: Date) => new Intl.DateTimeFormat(locale(), { day: 'numeric', month: 'short', timeZone: 'UTC' }).format(date)
