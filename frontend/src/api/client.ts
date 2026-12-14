// Client HTTP de l'interface (A3.2) : erreurs, motif d'un écart, requête.
import { describeError, describeIssues, type Issue } from '../lib/apiError'
import { lang, tr } from '../lib/i18n'
import { countsAsActivity, shareActivity, sharedActivity } from '../lib/idle'
import { parseRetryAfter } from '../lib/rateLimit'

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    /** 429 : secondes à attendre, lues dans l'en-tête Retry-After (rc.25, B-04) */
    public retryAfter: number | null = null,
    /** 409 : l'écran est parti d'un état ancien, quelqu'un a modifié entre-temps (B-17, rc.26) */
    public stale = false,
    /** 422 : le projet est lancé, le serveur demande le motif d'un écart à la référence (X-Setline-Reason) */
    public needsReason = false,
    /** Erreurs par champ (cahier 0.7, § 4.3) : la coque des fenêtres les range sous leurs champs */
    public issues: Issue[] = [],
    /** Code stable du refus (0.8.1), « project.not_found » : à tester plutôt que le texte */
    public code: string | null = null,
  ) {
    super(message)
  }
}

/** Appelée quand la session a expiré : l'application revient à la page de connexion. */
let onUnauthenticated: () => void = () => {}

export function whenUnauthenticated(handler: () => void) {
  onUnauthenticated = handler
}

/** Dernier échange accepté par le serveur (RGAA 13.1, 0.9.2) : il repousse la fin de session. */
let lastActivity = Date.now()

/** Partagée entre onglets : un onglet actif tient la session ouverte pour les autres (0.9.2) */
export const lastApiActivity = () => sharedActivity(lastActivity)

/** Corbeille (lot CA) : une suppression annonce son élément ; l'interface propose « Annuler ». */
type TrashListener = (id: string, label: string) => void

let onTrashed: TrashListener | null = null

export function listenTrash(listener: TrashListener | null) {
  onTrashed = listener
}

/** La personne a renoncé à donner le motif d'un écart à la référence : rien n'a été enregistré. */
export class ReasonDeclined extends Error {
  /** Marque propre : sans elle, le type serait celui de toute erreur et `isDeclined` ne trierait rien */
  readonly declined = true
  constructor() {
    super(tr('Rien n’est enregistré : aucun motif n’a été donné.'))
  }
}

export const isDeclined = (error: unknown): error is ReasonDeclined => error instanceof ReasonDeclined

/** Pose la question du motif (rc.27) : branchée par l'écran de confirmation ; null : la personne renonce */
let reasonAsker: (() => Promise<string | null>) | null = null

export function onReasonNeeded(asker: (() => Promise<string | null>) | null) {
  reasonAsker = asker
}

/** En-tête interne : l'appelant gère lui-même le motif (annuler un déplacement le garde) */
export const OWN_REASON = 'X-Setline-Own-Reason'

/** Renvoie la même requête avec le motif : dans son corps JSON, ou dans le formulaire d'un envoi de fichier */
function withReasonBody(init: RequestInit, reason: string): RequestInit {
  if (init.body instanceof FormData) {
    const form = new FormData()
    init.body.forEach((value, key) => form.append(key, value))
    form.set('reason', reason)
    return { ...init, body: form }
  }
  const body = typeof init.body === 'string' && init.body ? JSON.parse(init.body) : {}
  return { ...init, body: JSON.stringify({ ...body, reason }) }
}

/**
 * Toute écriture qui déplace la référence d'un projet lancé est refusée sans motif (422,
 * `X-Setline-Reason`, rien d'écrit) : le motif est demandé une fois, puis la même requête est renvoyée.
 */
export async function request<T>(path: string, init: RequestInit = {}, as: 'json' | 'text' | 'blob' = 'json'): Promise<T> {
  try {
    return await attempt<T>(path, init, as)
  } catch (error) {
    const own = Boolean((init.headers as Record<string, string> | undefined)?.[OWN_REASON])
    if (!needsReason(error) || own || !reasonAsker) throw error
    const reason = await reasonAsker()
    if (reason === null) throw new ReasonDeclined()
    return attempt<T>(path, withReasonBody(init, reason), as)
  }
}

async function attempt<T>(path: string, init: RequestInit, as: 'json' | 'text' | 'blob') {
  const { [OWN_REASON]: _own, ...custom } = (init.headers ?? {}) as Record<string, string>
  const response = await fetch(`/api${path}`, {
    ...init,
    credentials: 'same-origin',
    // Un envoi de fichier fixe lui-même son en-tête (multipart)
    // Langue de l'écran (lot LB, rc.21) : le serveur y compose notifications et courriels
    // quand le compte n'a pas de langue enregistrée
    headers: {
      ...(init.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      'X-Setline-Lang': lang() === 'en' ? 'en' : 'fr',
      ...custom,
    },
  })
  // Défi Kerberos du dossier réseau (1.0.8) : le navigateur n'a pas de ticket à présenter ; la
  // session Setlines, elle, reste ouverte (le panneau propose alors le chemin à copier)
  const negotiate = response.headers.get('WWW-Authenticate')?.startsWith('Negotiate') ?? false
  if (response.status === 401 && !negotiate && !path.startsWith('/auth/') && !path.startsWith('/public/')) onUnauthenticated()
  if (response.ok && countsAsActivity(path)) {
    lastActivity = Date.now()
    shareActivity(lastActivity)
  }
  if (!response.ok) {
    const retryAfter = response.status === 429 ? parseRetryAfter(response.headers.get('Retry-After')) : null
    let detail = describeError(response.status, null, tr('Action refusée ({status})', { status: response.status }), retryAfter)
    let raw: unknown = null
    let code: string | null = null
    let bodyField: string | null = null
    try {
      const body = await response.json()
      raw = body.detail
      code = typeof body.code === 'string' ? body.code : null
      bodyField = typeof body.field === 'string' ? body.field : null
      // Gabarit traduisible (0.8.1) : traduit, puis rempli de ses valeurs
      if (typeof body.template === 'string' && body.params && typeof body.params === 'object') raw = { template: body.template, params: body.params }
      detail = describeError(response.status, raw, detail, retryAfter)
    } catch {
      /* corps non JSON */
    }
    // Champ fautif désigné par le serveur : au corps depuis la 0.8.1, en en-tête depuis la 0.7.1
    const field = response.headers.get('X-Setline-Field') ?? (Array.isArray(raw) ? null : bodyField)
    const issues = raw === null ? [field ? { field, text: detail } : { text: detail }] : describeIssues(response.status, raw, field, retryAfter)
    throw new ApiError(response.status, detail, retryAfter, response.headers.get('X-Setline-Stale') === '1', response.headers.get('X-Setline-Reason') === '1', issues, code)
  }
  const trashed = response.headers.get('X-Setline-Trash')
  if (trashed && onTrashed) onTrashed(trashed, decodeURIComponent(response.headers.get('X-Setline-Trash-Label') ?? ''))
  if (response.status === 204) return undefined as T // pas de contenu
  return (as === 'json' ? response.json() : as === 'blob' ? response.blob() : response.text()) as Promise<T>
}

export const send = (method: string, body?: unknown): RequestInit => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
})

/** Version vue par l'écran (B-17, rc.26) : le serveur refuse (409) si elle n'est plus la bonne */
export const ifMatch = (init: RequestInit, version?: number): RequestInit =>
  version === undefined ? init : { ...init, headers: { ...(init.headers as Record<string, string> | undefined), 'If-Match': String(version) } }

/** Refus pour état ancien : recharger les données en gardant la saisie */
export const isStale = (error: unknown): error is ApiError => error instanceof ApiError && error.stale

/** Refus qui demande un motif : l'écran le demande puis renvoie la même requête (lib/reason.ts) */
export const needsReason = (error: unknown): error is ApiError => error instanceof ApiError && error.needsReason
