import 'leaflet/dist/leaflet.css'

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import L from 'leaflet'
import { useEffect, useMemo, useRef, useState } from 'react'

import { api, type Site, type Sites, type Weather } from '../../api'
import { cn } from '../../lib/cn'
import { projectPath } from '../../lib/router'
import { EntityIcon, IconPicker } from '../../components/Marks'
import { WeatherIcon, weatherLabel } from '../../components/WeatherIcon'
import { Button } from '../../components/ui/Button'
import { RowMenu, type Action } from '../../components/ui/ContextMenu'
import { Card } from '../../components/ui/Card'
import { askConfirm } from '../../components/ui/confirm'
import { FormShell } from '../../components/ui/FormShell'
import type { Issue } from '../../lib/apiError'
import { Field, Input } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { percentText, tr } from '../../lib/i18n'
import { CodedName } from '../../components/ui/CodeMark'

const ORDER: Weather[] = ['rough', 'swell', 'calm']

/** Météo la plus forte des projets d'un site ; neutre s'il n'en porte aucun visible. */
function siteWeather(site: Pick<Site, 'projects'>): Weather | null {
  return ORDER.find((w) => site.projects.some((p) => p.weather === w)) ?? null
}

const css = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || 'currentColor' // jeton absent (tests) : la couleur du texte, jamais une couleur en dur

/**
 * Carte des sites (lot CO) : chaque site est un point coloré par la météo la plus forte de ses
 * projets ; un clic montre ses projets. Les responsables ajoutent un site d'un clic sur la carte.
 */
export default function SitesView() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['sites'], queryFn: api.sites.list })
  const [selected, setSelected] = useState<string | null>(null)
  const [draft, setDraft] = useState<{ latitude: number; longitude: number } | null>(null)
  const [adding, setAdding] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const map = useRef<L.Map | null>(null)
  const layer = useRef<L.LayerGroup | null>(null)
  const data = q.data
  const set = (d: Sites) => qc.setQueryData(['sites'], d)
  const remove = useMutation({
    mutationFn: (id: string) => api.sites.remove(id),
    onSuccess: (d) => {
      set(d)
      setSelected(null)
      toast.success(tr('Site supprimé'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const update = useMutation({
    mutationFn: ({ id, icon }: { id: string; icon: string | null }) => api.sites.update(id, { icon }),
    onSuccess: set,
    onError: (e: Error) => toast.error(e.message),
  })

  // Carte créée une fois ; le fond vient du réglage de l'installation (aucun si vide)
  useEffect(() => {
    if (!box.current || map.current || !data) return
    const m = L.map(box.current, { zoomControl: true, attributionControl: true })
    if (data.tiles) L.tileLayer(data.tiles, { attribution: data.attribution, maxZoom: 19 }).addTo(m)
    layer.current = L.layerGroup().addTo(m)
    map.current = m
    const points = data.sites.map((s) => L.latLng(s.latitude, s.longitude))
    if (points.length) m.fitBounds(L.latLngBounds(points).pad(0.25))
    else m.setView([46.6, 2.4], 6)
    return () => {
      m.remove()
      map.current = null
    }
  }, [data])

  // Clic sur la carte : position d'un nouveau site (responsables seulement)
  useEffect(() => {
    const m = map.current
    if (!m) return
    const onClick = (e: L.LeafletMouseEvent) => {
      if (adding) {
        setDraft({ latitude: Math.round(e.latlng.lat * 1e5) / 1e5, longitude: Math.round(e.latlng.lng * 1e5) / 1e5 })
        setAdding(false)
      }
    }
    m.on('click', onClick)
    box.current?.classList.toggle('cursor-crosshair', adding)
    return () => {
      m.off('click', onClick)
    }
  }, [adding, data])

  // Points des sites
  useEffect(() => {
    const g = layer.current
    if (!g || !data) return
    g.clearLayers()
    for (const s of data.sites) {
      const w = siteWeather(s)
      const color = w ? css(`--sl-${w}`) : css('--sl-muted')
      const marker = L.circleMarker([s.latitude, s.longitude], {
        radius: selected === s.id ? 12 : 9,
        color: css('--sl-surface'),
        weight: 2,
        fillColor: color,
        fillOpacity: 0.95,
      })
      marker.bindTooltip(tr('{name} · {length} projet{v}', { name: s.name, length: s.projects.length, v: s.projects.length > 1 ? 's' : '' }))
      marker.on('click', () => setSelected(s.id))
      marker.addTo(g)
    }
  }, [data, selected])

  const current = useMemo(() => data?.sites.find((s) => s.id === selected) ?? null, [data, selected])
  if (q.isError) return <p className="m-0 text-muted">{(q.error as Error).message}</p>
  if (!data) return <p className="m-0 text-muted">{tr('Chargement de la carte des sites…')}</p>

  return (
    <div className="grid min-w-0 gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">
      <Card className="relative min-h-[520px] overflow-hidden p-0">
        <div ref={box} className="absolute inset-0 z-0" role="region" aria-label={tr('Carte des sites')} />
        {data.can_manage && (
          <div className="absolute top-3 right-3 z-[500] flex gap-2">
            <Button size="sm" variant={adding ? 'primary' : 'secondary'} onClick={() => setAdding((a) => !a)}>
              {adding ? tr('Cliquez sur la carte…') : tr('Ajouter un site')}
            </Button>
          </div>
        )}
      </Card>
      <Card className="flex max-h-[620px] flex-col overflow-hidden">
        {current ? (
          <div className="flex flex-col">
            <div className="flex items-start gap-2 border-b border-line px-4 py-3">
              <EntityIcon name={current.icon} size={18} className="mt-0.5 text-muted" />
              <div className="flex min-w-0 flex-1 flex-col">
                <span className="font-semibold">{current.name}</span>
                {current.address && <span className="text-[length:var(--sl-text-small)] text-muted">{current.address}</span>}
              </div>
              <Button size="sm" variant="ghost" onClick={() => setSelected(null)} aria-label={tr('Revenir à la liste des sites')}>
                ×
              </Button>
            </div>
            <ul className="m-0 flex list-none flex-col p-0">
              {current.projects.length === 0 && <li className="px-4 py-3 text-muted">{tr('Aucun projet visible sur ce site.')}</li>}
              {current.projects.map((p) => (
                <li key={p.id} className="border-b border-line last:border-0">
                  <a href={projectPath(p.id)} className="flex items-center gap-2 px-4 py-2.5 text-ink no-underline hover:bg-sunken">
                    <WeatherIcon weather={p.weather} size={16} />
                    <EntityIcon name={p.icon} className="text-muted" />
                    <CodedName code={p.code} name={p.name} className="flex-1" />
                    <span className="font-data text-[length:var(--sl-text-small)] text-muted" title={weatherLabel[p.weather]}>
                      {percentText(p.progress)}
                    </span>
                  </a>
                </li>
              ))}
            </ul>
            {data.can_manage && (
              <div className="flex flex-wrap items-center gap-2 border-t border-line px-4 py-3">
                <IconPicker value={current.icon} label={current.name} onPick={(icon) => update.mutate({ id: current.id, icon })} />
                <Button
                  size="sm"
                  variant="ghost"
                  className="ml-auto"
                  onClick={async () => {
                    if (await askConfirm(tr('Supprimer le site « {name} » ?', { name: current.name }), tr('Les projets restent ; seul leur lien vers ce site disparaît.'))) remove.mutate(current.id)
                  }}
                >{tr('Supprimer le site')}</Button>
              </div>
            )}
          </div>
        ) : (
          <ul className="m-0 flex list-none flex-col overflow-y-auto p-0">
            {data.sites.length === 0 && (
              <li className="px-4 py-3 text-muted">{data.can_manage ? tr('Aucun site : « Ajouter un site », puis cliquez sur la carte.') : tr('Aucun site pour l’instant.')}</li>
            )}
            {data.sites.map((s) => {
              const w = siteWeather(s)
              const focus = () => {
                setSelected(s.id)
                map.current?.setView([s.latitude, s.longitude], Math.max(map.current.getZoom(), 15))
              }
              return (
                <RowMenu
                  key={s.id}
                  actions={[
                    { heading: s.name },
                    { label: tr('Voir sur la carte'), onSelect: focus },
                    ...s.projects.slice(0, 5).map((p) => ({ label: tr('Ouvrir {name}', { name: p.name }), onSelect: () => (window.location.hash = projectPath(p.id)) })),
                    ...(data.can_manage
                      ? ([
                          'separator',
                          {
                            label: tr('Supprimer le site'),
                            danger: true,
                            onSelect: async () => {
                              if (await askConfirm(tr('Supprimer le site « {name} » ?', { name: s.name }), tr('Les projets restent ; seul leur lien vers ce site disparaît.'))) remove.mutate(s.id)
                            },
                          },
                        ] as Action[])
                      : []),
                  ]}
                >
                <li className="border-b border-line last:border-0">
                  <button
                    type="button"
                    onClick={focus}
                    className="flex w-full items-center gap-2 px-4 py-2.5 text-left hover:bg-sunken"
                  >
                    <span className={cn('size-2.5 shrink-0 rounded-full', w ? { calm: 'bg-calm', swell: 'bg-swell', rough: 'bg-rough' }[w] : 'bg-line-strong')} aria-hidden="true" />
                    <EntityIcon name={s.icon} className="text-muted" />
                    <span className="min-w-0 flex-1 truncate" title={s.name}>{s.name}</span>
                    <span className="text-[length:var(--sl-text-small)] text-muted">{tr('{length} projet{v}', { length: s.projects.length, v: s.projects.length > 1 ? 's' : '' })}</span>
                  </button>
                </li>
                </RowMenu>
              )
            })}
          </ul>
        )}
      </Card>
      {draft && <NewSite at={draft} onClose={() => setDraft(null)} onDone={set} />}
    </div>
  )
}

function NewSite({ at, onClose, onDone }: { at: { latitude: number; longitude: number }; onClose: () => void; onDone: (d: Sites) => void }) {
  const [name, setName] = useState('')
  const [address, setAddress] = useState('')
  const validate = (): Issue[] => (name.trim().length < 2 ? [{ field: 'name', text: tr('Le nom du site est à renseigner (deux caractères au moins)') }] : [])
  const submit = async () => {
    const d = await api.sites.create({ name: name.trim(), address: address.trim() || null, ...at })
    onDone(d)
    toast.success(tr('Site « {trim} » ajouté', { trim: name.trim() }))
  }
  return (
    <FormShell
      variant="center"
      onClose={onClose}
      title={tr('Nouveau site')}
      description={tr('Position : {latitude}, {longitude}. Reliez-y des projets depuis leurs paramètres (Paramètres du projet › Sites).', { latitude: at.latitude, longitude: at.longitude })}
      validate={validate}
      onSubmit={submit}
      submitLabel={tr('Ajouter le site')}
    >
      <Field name="name" label={tr('Nom')} required>{(id, hint, invalid) => <Input id={id} value={name} maxLength={120} onChange={(e) => setName(e.target.value)} placeholder={tr('École Jules-Ferry')} aria-describedby={hint} aria-invalid={invalid} aria-required />}</Field>
      <Field name="address" label={tr('Adresse (facultative)')}>{(id, hint, invalid) => <Input id={id} value={address} maxLength={250} onChange={(e) => setAddress(e.target.value)} aria-describedby={hint} aria-invalid={invalid} />}</Field>
    </FormShell>
  )
}
