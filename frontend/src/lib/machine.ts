/**
 * Surveillance de la machine (lot RG, rc.18) : états, seuils, regroupement et disposition du
 * schéma d'architecture, sans interface. Le relevé vient du serveur (releve-machine.sh) ; rien
 * n'est codé pour deux instances : une machine porte un frontal, des instances, des conteneurs.
 */
import type { MachineContainer, MachineInstance, MachineInterruption, MachineNetwork, PlatformMachine } from '../api'
import { tr, locale } from './i18n'

/** ok : vert ; warn : à surveiller ; bad : en défaut ; off : inconnu ou sans objet. */
export type Level = 'ok' | 'warn' | 'bad' | 'off'

const RANK: Record<Level, number> = { off: 0, ok: 1, warn: 2, bad: 3 }

/** Le pire de plusieurs états ; « off » ne l'emporte que s'il est seul. */
export function worst(levels: Level[]): Level {
  return levels.reduce<Level>((a, b) => (RANK[b] > RANK[a] ? b : a), 'off')
}

/** Seuils, en pour cent ; le disque suit DISQUE_MAX_POURCENT de verifier.sh (85). */
export const THRESHOLDS = {
  mem: { warn: 80, bad: 92 },
  disk: { warn: 75, bad: 85 },
  swap: { warn: 50, bad: 80 },
  /** Charge sur une minute, rapportée au nombre de cœurs */
  load: { warn: 1, bad: 2 },
  /** Délai d'une sortie réseau, en millisecondes */
  latency: { warn: 2000 },
} as const

export function byThreshold(value: number | null | undefined, t: { warn: number; bad: number }): Level {
  if (value == null || Number.isNaN(value)) return 'off'
  return value >= t.bad ? 'bad' : value >= t.warn ? 'warn' : 'ok'
}

const pct = (part: number, total: number) => (total > 0 ? Math.round((part * 1000) / total) / 10 : 0)

function memPercent(host: NonNullable<PlatformMachine['host']>): number {
  return pct(host.mem_total - host.mem_available, host.mem_total)
}

function swapPercent(host: NonNullable<PlatformMachine['host']>): number | null {
  return host.swap_total > 0 ? pct(host.swap_total - host.swap_free, host.swap_total) : null
}

export function containerLevel(c: Pick<MachineContainer, 'state' | 'health'>): Level {
  if (c.state === 'running') return c.health === 'unhealthy' ? 'bad' : c.health === 'starting' ? 'warn' : 'ok'
  if (c.state === 'exited' || c.state === 'dead') return 'bad'
  return 'warn' // restarting, created, paused, removing
}

export function instanceLevel(i: MachineInstance): Level {
  return i.containers.length ? worst(i.containers.map(containerLevel)) : 'off'
}

function networkLevel(n: MachineNetwork): Level {
  if (!n.ok) return 'bad'
  return n.ms != null && n.ms >= THRESHOLDS.latency.warn ? 'warn' : 'ok'
}

export interface Tile {
  key: 'mem' | 'disk' | 'load' | 'network'
  label: string
  value: string
  hint: string
  level: Level
}

/** Les quatre tuiles du haut : mémoire, disque, charge, réseau. */
export function tiles(m: PlatformMachine): Tile[] {
  const h = m.host
  if (!h) return []
  const mem = memPercent(h)
  const swap = swapPercent(h)
  const disk = m.disks.reduce<PlatformMachine['disks'][number] | null>((a, d) => (!a || d.percent > a.percent ? d : a), null)
  const perCore = h.cores > 0 ? h.load1 / h.cores : h.load1
  const down = m.network.filter((n) => !n.ok)
  return [
    {
      key: 'mem',
      label: tr('Mémoire'),
      value: `${fmtPercent(mem)} %`,
      hint: `${bytes(h.mem_total - h.mem_available)} sur ${bytes(h.mem_total)}` + (swap != null ? tr(' · échange {fmtPercent} %', { fmtPercent: fmtPercent(swap) }) : tr(' · sans échange')),
      level: worst([byThreshold(mem, THRESHOLDS.mem), byThreshold(swap, THRESHOLDS.swap)]),
    },
    {
      key: 'disk',
      label: tr('Disque'),
      value: disk ? `${fmtPercent(disk.percent)} %` : '—',
      hint: disk ? tr('{bytes} libres sur {bytes2}', { bytes: bytes(disk.total - disk.used), bytes2: bytes(disk.total) }) + (m.disks.length > 1 ? tr(' · {length} volumes', { length: m.disks.length }) : '') : tr('non relevé'),
      level: disk ? byThreshold(disk.percent, THRESHOLDS.disk) : 'off',
    },
    {
      key: 'load',
      label: tr('Charge'),
      // Charge rapportée aux cœurs (0.1.4) : « 0,67 / 2 », et la part de la capacité
      value: h.cores > 0 ? `${h.load1.toLocaleString(locale(), { maximumFractionDigits: 2 })} / ${h.cores}` : h.load1.toLocaleString(locale(), { maximumFractionDigits: 2 }),
      hint:
        (h.cores > 0 ? tr('{n} % de la capacité', { n: fmtPercent(Math.round(perCore * 100)) }) + ' · ' : '') +
        tr('15 min : {toLocaleString} · en marche depuis {duration}', { toLocaleString: h.load15.toLocaleString(locale(), { maximumFractionDigits: 2 }), duration: duration(h.uptime_s) }),
      level: byThreshold(perCore, THRESHOLDS.load),
    },
    {
      key: 'network',
      label: tr('Accès réseau'),
      value: m.network.length ? (down.length ? tr('{length} en défaut', { length: down.length }) : tr('Joignable')) : '—',
      hint: m.network.length ? (down.length ? down.map((n) => n.label).join(', ') : tr('{length} sortie{v} vérifiée{v2}', { length: m.network.length, v: m.network.length > 1 ? 's' : '', v2: m.network.length > 1 ? 's' : '' })) : tr('non relevé'),
      level: m.network.length ? worst(m.network.map(networkLevel)) : 'off',
    },
  ]
}

/** État d'ensemble : le pire de tout, et « à surveiller » au moins si le relevé est en retard. */
export function overall(m: PlatformMachine): Level {
  if (m.status === 'absent') return 'off'
  const levels: Level[] = [...tiles(m).map((t) => t.level), ...m.instances.map(instanceLevel)]
  if (m.host && !m.host.docker_ok) levels.push('bad')
  if (m.status === 'late') levels.push('warn')
  return worst(levels)
}

// --- Libellés ---

const SERVICE_LABEL: Record<string, string> = {
  caddy: 'Caddy',
  web: tr('Interface'),
  api: 'API',
  watch: tr('Veille'),
  mailbox: tr('Courriels reçus'),
  db: tr('Base'),
  backup: tr('Sauvegarde'),
  'relais-ia': tr('Relais IA'),
}
const SERVICE_ORDER = ['caddy', 'web', 'api', 'watch', 'mailbox', 'db', 'backup', 'relais-ia']

export const serviceLabel = (s: string) => SERVICE_LABEL[s] ?? s

export function sortContainers<T extends { service: string }>(list: T[]): T[] {
  const rank = (s: string) => (SERVICE_ORDER.includes(s) ? SERVICE_ORDER.indexOf(s) : SERVICE_ORDER.length)
  return [...list].sort((a, b) => rank(a.service) - rank(b.service) || a.service.localeCompare(b.service))
}

const INSTANCE_LABEL: Record<string, string> = { frontal: tr('Frontal'), demo: tr('Démonstration'), essai: tr('Essai') }
export const instanceLabel = (name: string) => INSTANCE_LABEL[name] ?? name.charAt(0).toUpperCase() + name.slice(1)

export const STATE_LABEL: Record<string, string> = {
  running: tr('en marche'),
  exited: tr('arrêté'),
  dead: tr('hors service'),
  restarting: tr('redémarre'),
  created: tr('créé, pas démarré'),
  paused: tr('en pause'),
  removing: tr('en suppression'),
}

export const HEALTH_LABEL: Record<string, string> = { healthy: tr('contrôle de santé réussi'), unhealthy: tr('contrôle de santé en échec'), starting: tr('contrôle de santé en cours') }

export const INTERRUPTION_LABEL: Record<MachineInterruption['kind'], string> = {
  restart: tr('Redémarrage'),
  unhealthy: tr('Contrôle de santé en échec'),
  stopped: tr('Conteneur arrêté'),
  reboot: tr('Redémarrage de la machine'),
  network: tr('Accès réseau perdu'),
  docker: tr('Docker injoignable'),
}

export const LEVEL_LABEL: Record<Level, string> = { ok: tr('Normal'), warn: tr('À surveiller'), bad: tr('En défaut'), off: tr('Inconnu') }

// --- Formats ---

export function fmtPercent(v: number): string {
  return v.toLocaleString(locale(), { maximumFractionDigits: 1 })
}

export function bytes(n: number | null | undefined): string {
  if (n == null) return '—'
  const units = ['o', tr('Ko'), tr('Mo'), tr('Go'), tr('To')]
  let v = n
  let i = 0
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024
    i += 1
  }
  return `${v.toLocaleString(locale(), { maximumFractionDigits: v < 10 && i > 0 ? 1 : 0 })} ${units[i]}`
}

/** « 45 s », « 12 min », « 2 h 05 », « 3 j 4 h ». */
export function duration(seconds: number): string {
  const s = Math.max(0, Math.round(seconds))
  if (s < 60) return `${s} s`
  const m = Math.floor(s / 60)
  if (m < 60) return `${m} min`
  const h = Math.floor(m / 60)
  if (h < 24) return `${h} h ${String(m % 60).padStart(2, '0')}`
  const d = Math.floor(h / 24)
  return h % 24 ? `${d} j ${h % 24} h` : `${d} j`
}

// --- Courbes ---

/** Tracé d'une courbe (0 à `max`) dans un cadre w × h ; vide sous deux points. */
export function sparkPath(values: number[], w: number, h: number, max = 100): string {
  if (values.length < 2) return ''
  const step = w / (values.length - 1)
  const y = (v: number) => Math.round((h - (Math.min(Math.max(v, 0), max) / max) * h) * 10) / 10
  return values.map((v, i) => `${i ? 'L' : 'M'}${Math.round(i * step * 10) / 10} ${y(v)}`).join(' ')
}

// --- Schéma d'architecture ---

export interface Box {
  x: number
  y: number
  w: number
  h: number
}

export interface DiagramContainer extends Box {
  c: MachineContainer
  level: Level
}

export interface DiagramInstance extends Box {
  instance: MachineInstance
  level: Level
  containers: DiagramContainer[]
}

export interface DiagramExternal extends Box {
  n: MachineNetwork
  level: Level
}

export interface Diagram {
  width: number
  height: number
  internet: Box
  frontal: (Box & { instance: MachineInstance | null; level: Level; containers: DiagramContainer[] }) | null
  instances: DiagramInstance[]
  externals: DiagramExternal[]
  /** Liaisons : d'un point à un autre, colorées selon l'état de leur destination ou de leur sortie */
  links: { from: [number, number]; to: [number, number]; level: Level; dashed?: boolean }[]
}

const PAD = 12
const GAP = 16
const ROW = 30
const HEAD = 44

/**
 * Disposition : Internet en haut, le frontal, puis les instances en colonnes (une seule au
 * téléphone), leurs conteneurs empilés, et les sorties vers l'extérieur en bas.
 */
export function layout(m: PlatformMachine, columns: number, width = columns > 1 ? 760 : 340): Diagram {
  const frontalInstance = m.instances.find((i) => i.role === 'frontal') ?? null
  const instances = m.instances.filter((i) => i.role !== 'frontal')
  const cols = Math.max(1, Math.min(columns, instances.length || 1))
  const colW = (width - PAD * 2 - GAP * (cols - 1)) / cols
  const links: Diagram['links'] = []

  const internet: Box = { x: width / 2 - 70, y: PAD, w: 140, h: 30 }
  let y = internet.y + internet.h + GAP + 6

  const frontalW = Math.min(width - PAD * 2, 300)
  const frontalContainers = sortContainers(frontalInstance?.containers ?? [])
  const frontalH = HEAD + Math.max(1, frontalContainers.length) * ROW
  const frontal = {
    x: width / 2 - frontalW / 2,
    y,
    w: frontalW,
    h: frontalH,
    instance: frontalInstance,
    level: frontalInstance ? instanceLevel(frontalInstance) : ('off' as Level),
    containers: frontalContainers.map((c, i) => ({ x: width / 2 - frontalW / 2 + 8, y: y + HEAD - 6 + i * ROW, w: frontalW - 16, h: ROW - 6, c, level: containerLevel(c) })),
  }
  links.push({ from: [width / 2, internet.y + internet.h], to: [width / 2, frontal.y], level: frontal.level })
  y = frontal.y + frontal.h + GAP + 10

  const placed: DiagramInstance[] = []
  for (let row = 0; row * cols < instances.length; row += 1) {
    const slice = instances.slice(row * cols, row * cols + cols)
    const rowH = Math.max(...slice.map((i) => HEAD + Math.max(1, i.containers.length) * ROW))
    slice.forEach((inst, k) => {
      const x = PAD + k * (colW + GAP)
      const containers = sortContainers(inst.containers)
      const box: DiagramInstance = {
        x,
        y,
        w: colW,
        h: rowH,
        instance: inst,
        level: instanceLevel(inst),
        containers: containers.map((c, i) => ({ x: x + 8, y: y + HEAD - 6 + i * ROW, w: colW - 16, h: ROW - 6, c, level: containerLevel(c) })),
      }
      placed.push(box)
      links.push({ from: [width / 2, frontal.y + frontal.h], to: [x + colW / 2, y], level: box.level })
    })
    y += rowH + GAP + 10
  }

  const externals: DiagramExternal[] = []
  if (m.network.length) {
    const ecols = Math.max(1, Math.min(m.network.length, columns > 1 ? 3 : 1))
    const ew = (width - PAD * 2 - GAP * (ecols - 1)) / ecols
    m.network.forEach((n, i) => {
      const r = Math.floor(i / ecols)
      const k = i % ecols
      const ext: DiagramExternal = { x: PAD + k * (ew + GAP), y: y + r * (40 + GAP), w: ew, h: 40, n, level: networkLevel(n) }
      externals.push(ext)
      for (const user of n.used_by) {
        const from = placed.find((p) => p.instance.name === user)
        if (from) links.push({ from: [from.x + from.w / 2, from.y + from.h], to: [ext.x + ext.w / 2, ext.y], level: ext.level, dashed: true })
      }
    })
    y += Math.ceil(m.network.length / ecols) * (40 + GAP)
  }

  return { width, height: y + PAD - GAP, internet, frontal, instances: placed, externals, links }
}

/** Interruptions en cours d'abord, puis les plus récentes. */
export function sortInterruptions(list: MachineInterruption[]): MachineInterruption[] {
  return [...list].sort((a, b) => Number(!!a.ended_at) - Number(!!b.ended_at) || b.started_at.localeCompare(a.started_at))
}
