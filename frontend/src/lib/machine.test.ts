import { describe, expect, it } from 'vitest'

import type { MachineInstance, PlatformMachine } from '../api'
import { byThreshold, bytes, containerLevel, duration, instanceLevel, layout, overall, sortContainers, sortInterruptions, sparkPath, tiles, worst } from './machine'

const c = (service: string, state = 'running', health: string | null = null) => ({
  name: `setline-x-${service}-1`,
  service,
  image: `img/${service}`,
  state,
  health,
  restarts: 0,
  started_at: null,
  mem_bytes: null,
  mem_limit: null,
  cpu_percent: null,
})

const inst = (name: string, role: MachineInstance['role'], containers = [c('api'), c('db')]): MachineInstance => ({ name, role, domain: null, containers })

const GIB = 1024 ** 3

function machine(over: Partial<PlatformMachine> = {}): PlatformMachine {
  return {
    status: 'ok',
    unreadable: false,
    date: '2026-11-03T10:00:00Z',
    age_s: 20,
    host: { mem_total: 8 * GIB, mem_available: 6 * GIB, swap_total: 2 * GIB, swap_free: 2 * GIB, load1: 0.4, load5: 0.3, load15: 0.2, cores: 4, uptime_s: 90000, boot_at: null, docker_ok: true },
    disks: [{ label: 'Données de Setlines', mount: '/', total: 100 * GIB, used: 40 * GIB, percent: 40 }],
    instances: [inst('frontal', 'frontal', [c('caddy')]), inst('demo', 'instance'), inst('essai', 'instance')],
    network: [{ id: 'dns', label: 'DNS', used_by: ['demo', 'essai'], ok: true, ms: 12 }],
    history: [],
    interruptions: [],
    ...over,
  }
}

describe('états', () => {
  it('prend le pire, « inconnu » seulement s’il est seul', () => {
    expect(worst(['ok', 'off', 'warn'])).toBe('warn')
    expect(worst(['off'])).toBe('off')
    expect(worst([])).toBe('off')
  })
  it('applique les seuils', () => {
    expect(byThreshold(50, { warn: 75, bad: 85 })).toBe('ok')
    expect(byThreshold(75, { warn: 75, bad: 85 })).toBe('warn')
    expect(byThreshold(90, { warn: 75, bad: 85 })).toBe('bad')
    expect(byThreshold(null, { warn: 75, bad: 85 })).toBe('off')
  })
  it('qualifie un conteneur et une instance', () => {
    expect(containerLevel(c('api'))).toBe('ok')
    expect(containerLevel(c('api', 'running', 'unhealthy'))).toBe('bad')
    expect(containerLevel(c('api', 'running', 'starting'))).toBe('warn')
    expect(containerLevel(c('api', 'exited'))).toBe('bad')
    expect(containerLevel(c('api', 'restarting'))).toBe('warn')
    expect(instanceLevel(inst('essai', 'instance', [c('api'), c('db', 'exited')]))).toBe('bad')
    expect(instanceLevel(inst('essai', 'instance', []))).toBe('off')
  })
})

describe('tuiles', () => {
  it('donne mémoire, disque, charge et réseau', () => {
    const t = tiles(machine())
    expect(t.map((x) => x.key)).toEqual(['mem', 'disk', 'load', 'network'])
    expect(t[0]).toMatchObject({ value: '25 %', level: 'ok' })
    expect(t[1]).toMatchObject({ value: '40 %', level: 'ok' })
    expect(t[3]).toMatchObject({ value: 'Joignable', level: 'ok' })
  })
  it('rapporte la charge au nombre de cœurs', () => {
    const t = tiles(machine())
    expect(t[2].value).toBe('0,4 / 4')
    expect(t[2].hint).toMatch(/^10 % de la capacité · 15 min : 0,2/)
  })
  it('signale un disque plein, une charge forte et une sortie perdue', () => {
    const m = machine({
      disks: [
        { label: 'A', mount: '/', total: 100, used: 40, percent: 40 },
        { label: 'B', mount: '/var', total: 100, used: 90, percent: 90 },
      ],
      network: [{ id: 'smtp', label: 'SMTP', used_by: ['essai'], ok: false, ms: null }],
    })
    m.host!.load1 = 9
    const t = tiles(m)
    expect(t[1]).toMatchObject({ value: '90 %', level: 'bad' })
    expect(t[2].level).toBe('bad')
    expect(t[3]).toMatchObject({ value: '1 en défaut', hint: 'SMTP', level: 'bad' })
  })
  it('compte l’échange dans la mémoire', () => {
    const m = machine()
    m.host!.swap_free = 0.2 * GIB
    expect(tiles(m)[0].level).toBe('bad')
  })
})

describe('état d’ensemble', () => {
  it('relevé absent : inconnu ; en retard : au moins à surveiller', () => {
    expect(overall(machine({ status: 'absent', host: null, instances: [] }))).toBe('off')
    expect(overall(machine())).toBe('ok')
    expect(overall(machine({ status: 'late' }))).toBe('warn')
  })
  it('un conteneur en défaut ou Docker injoignable passe en défaut', () => {
    expect(overall(machine({ instances: [inst('essai', 'instance', [c('api', 'exited')])] }))).toBe('bad')
    const m = machine()
    m.host!.docker_ok = false
    expect(overall(m)).toBe('bad')
  })
})

describe('schéma', () => {
  it('place frontal, instances en colonnes et sorties, pour n instances', () => {
    const m = machine({ instances: [inst('frontal', 'frontal', [c('caddy')]), inst('demo', 'instance'), inst('essai', 'instance'), inst('client-a', 'instance', [c('api')])] })
    const d = layout(m, 3)
    expect(d.frontal?.instance?.name).toBe('frontal')
    expect(d.instances.map((i) => i.instance.name)).toEqual(['demo', 'essai', 'client-a'])
    expect(new Set(d.instances.map((i) => i.y)).size).toBe(1) // une seule rangée
    expect(d.externals).toHaveLength(1)
    // Internet → frontal, frontal → 3 instances, DNS ← demo et essai
    expect(d.links).toHaveLength(1 + 3 + 2)
    expect(d.height).toBeGreaterThan(d.externals[0].y)
  })
  it('empile les instances au téléphone', () => {
    const d = layout(machine(), 1)
    expect(d.instances[1].y).toBeGreaterThan(d.instances[0].y + d.instances[0].h)
    expect(d.width).toBe(340)
    for (const b of [...d.instances, ...d.externals]) expect(b.x + b.w).toBeLessThanOrEqual(d.width)
  })
  it('reste dessinable sans frontal ni instance', () => {
    const d = layout(machine({ instances: [], network: [] }), 2)
    expect(d.frontal?.instance).toBeNull()
    expect(d.instances).toEqual([])
  })
  it('range les conteneurs du frontal vers la base', () => {
    expect(sortContainers([c('db'), c('backup'), c('web'), c('zzz'), c('api')]).map((x) => x.service)).toEqual(['web', 'api', 'db', 'backup', 'zzz'])
  })
})

describe('formats', () => {
  it('écrit tailles et durées en français', () => {
    expect(bytes(512)).toBe('512 o')
    expect(bytes(1.5 * GIB)).toBe('1,5 Go')
    expect(bytes(null)).toBe('—')
    expect(duration(42)).toBe('42 s')
    expect(duration(600)).toBe('10 min')
    expect(duration(7500)).toBe('2 h 05')
    expect(duration(3 * 86400 + 4 * 3600)).toBe('3 j 4 h')
  })
  it('trace une courbe bornée', () => {
    expect(sparkPath([10], 100, 20)).toBe('')
    expect(sparkPath([0, 50, 150], 100, 20)).toBe('M0 20 L50 10 L100 0')
  })
  it('met les interruptions en cours en tête', () => {
    const list = sortInterruptions([
      { kind: 'restart', subject: 'a', detail: null, started_at: '2026-11-03T09:00:00Z', ended_at: '2026-11-03T09:00:00Z', duration_s: 0 },
      { kind: 'network', subject: 'b', detail: null, started_at: '2026-11-03T08:00:00Z', ended_at: null, duration_s: 60 },
      { kind: 'stopped', subject: 'c', detail: null, started_at: '2026-11-03T10:00:00Z', ended_at: '2026-11-03T10:05:00Z', duration_s: 300 },
    ])
    expect(list.map((i) => i.subject)).toEqual(['b', 'c', 'a'])
  })
})
