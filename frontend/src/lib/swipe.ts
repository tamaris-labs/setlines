/**
 * Balayage d'une ligne au doigt (lot DJ, mobile MG ; `docs/etudes/mobile.md` § 3.1 P1.5, § 3.3
 * P3.1). Module pur : il reçoit les positions du doigt et dit, au lâcher, si un geste est validé
 * et dans quel sens. Le composant (`SwipeRow`) ne fait que l'afficher.
 *
 * Règles :
 * - un mouvement d'abord vertical laisse la page défiler : la ligne ne bouge plus jusqu'au lâcher ;
 * - rien ne démarre près du bord gauche de l'écran (geste de retour d'iOS) ;
 * - seuil franc : au moins 35 % de la largeur de la ligne, ou un lancer net (vitesse et distance) ;
 * - un sens sans action ne bouge pas la ligne et ne valide rien.
 */

export type SwipeDirection = 'left' | 'right'

/** Bord gauche de l'écran réservé au retour du système, en pixels. */
export const EDGE_GUARD = 24
/** Mouvement en deçà duquel on ne décide pas encore de l'axe, en pixels. */
const AXIS_SLOP = 10
/** Part de la largeur à parcourir pour valider sans élan. */
export const COMMIT_RATIO = 0.35
/** Lancer : vitesse minimale (px/ms) et distance minimale (px). */
const FLING_VELOCITY = 0.6
const FLING_DISTANCE = 48
/** Délai après le lâcher pendant lequel le clic qui suit est ignoré, en millisecondes. */
const CLICK_WINDOW = 600

export interface SwipeState {
  axis: 'pending' | 'horizontal' | 'vertical' | 'ignored'
  x0: number
  y0: number
  width: number
  allowed: { left: boolean; right: boolean }
  /** Décalage affiché de la ligne (négatif vers la gauche) */
  offset: number
  /** Dernier échantillon, pour la vitesse au lâcher */
  lastX: number
  lastT: number
  velocity: number
}

export function startSwipe(x: number, y: number, t: number, width: number, allowed: { left: boolean; right: boolean }): SwipeState {
  const ignored = x < EDGE_GUARD || width <= 0 || (!allowed.left && !allowed.right)
  return { axis: ignored ? 'ignored' : 'pending', x0: x, y0: y, width, allowed, offset: 0, lastX: x, lastT: t, velocity: 0 }
}

function clampOffset(s: SwipeState, dx: number): number {
  if (dx > 0 && !s.allowed.right) return 0
  if (dx < 0 && !s.allowed.left) return 0
  return Math.max(-s.width, Math.min(s.width, dx))
}

export function moveSwipe(s: SwipeState, x: number, y: number, t: number): SwipeState {
  if (s.axis === 'ignored' || s.axis === 'vertical') return s
  const dx = x - s.x0
  const dy = y - s.y0
  let axis: SwipeState['axis'] = s.axis
  if (axis === 'pending') {
    if (Math.abs(dx) < AXIS_SLOP && Math.abs(dy) < AXIS_SLOP) return s
    // Le défilement l'emporte dès que le mouvement est au moins aussi vertical qu'horizontal
    axis = Math.abs(dx) > Math.abs(dy) ? 'horizontal' : 'vertical'
    if (axis === 'vertical') return { ...s, axis, offset: 0 }
  }
  const dt = t - s.lastT
  const velocity = dt > 0 ? (x - s.lastX) / dt : s.velocity
  return { ...s, axis, offset: clampOffset(s, dx), lastX: x, lastT: t, velocity }
}

/** Le geste en cours a-t-il passé le seuil (pour montrer qu'il sera validé au lâcher) ? */
export function isArmed(s: SwipeState): boolean {
  return s.axis === 'horizontal' && s.offset !== 0 && Math.abs(s.offset) >= COMMIT_RATIO * s.width
}

/** Au lâcher : le sens validé, ou rien. */
export function endSwipe(s: SwipeState, x: number, t: number): SwipeDirection | null {
  if (s.axis !== 'horizontal') return null
  const final = moveSwipe(s, x, s.y0, t)
  const offset = final.offset
  if (offset === 0) return null
  const dir: SwipeDirection = offset > 0 ? 'right' : 'left'
  const far = Math.abs(offset) >= COMMIT_RATIO * s.width
  // Un lancer compte s'il va dans le sens du décalage
  const fling = Math.abs(offset) >= FLING_DISTANCE && Math.abs(final.velocity) >= FLING_VELOCITY && Math.sign(final.velocity) === Math.sign(offset)
  return far || fling ? dir : null
}

/** Vrai si le doigt a vraiment fait glisser la ligne : le « clic » qui suit le lâcher est ignoré. */
const wasDragged = (s: SwipeState | null) => s !== null && s.axis === 'horizontal'

export interface SwipeController {
  down: (x: number, y: number, t: number, width: number) => void
  move: (x: number, y: number, t: number) => void
  up: (x: number, t: number) => void
  cancel: () => void
  /** Le dernier geste a-t-il fait glisser la ligne (le clic qui suit est alors ignoré) ? Une
   * seule lecture par geste : le clic suivant (clavier compris) redevient un clic. */
  dragged: (t?: number) => boolean
  /** Axe en cours, pour ne capturer le doigt qu'une fois le geste horizontal décidé */
  axis: () => SwipeState['axis'] | null
}

/**
 * Pilote d'une ligne balayable : le composant lui passe les événements du doigt, il rend le
 * décalage à afficher et, au lâcher, le sens validé. Testable sans navigateur.
 */
export function createSwipeController(opts: {
  allowed: () => { left: boolean; right: boolean }
  onOffset: (offset: number, armed: boolean) => void
  onCommit: (dir: SwipeDirection) => void
}): SwipeController {
  let s: SwipeState | null = null
  let last: SwipeState | null = null
  let upAt = 0
  const reset = () => {
    s = null
    opts.onOffset(0, false)
  }
  return {
    down(x, y, t, width) {
      s = startSwipe(x, y, t, width, opts.allowed())
      last = null
    },
    move(x, y, t) {
      if (!s) return
      const before = s.axis
      s = moveSwipe(s, x, y, t)
      if (s.axis === 'horizontal') opts.onOffset(s.offset, isArmed(s))
      else if (before !== s.axis) opts.onOffset(0, false)
    },
    up(x, t) {
      if (!s) return
      const dir = endSwipe(s, x, t)
      last = s
      upAt = t
      reset()
      if (dir) opts.onCommit(dir)
    },
    cancel() {
      last = s
      reset()
    },
    dragged: (t) => {
      // Le clic synthétique suit le lâcher de près ; au-delà, c'est un autre clic (clavier)
      const d = wasDragged(last ?? s) && (t === undefined || t - upAt < CLICK_WINDOW)
      last = null
      return d
    },
    axis: () => s?.axis ?? null,
  }
}
