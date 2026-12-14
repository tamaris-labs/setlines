import { useQuery } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'

import { api, type SuiviDocument } from '../../api'
import { day } from '../../lib/format'
import { readable, section, sectionsWith } from '../../lib/suivi'
import { addGesture, basketMarkdown, countBy, filterRows, gestureOf, OPEN_STATES, page, refTarget, removeGesture, STATES, stateTone, toggle, TYPES, type Gesture } from '../../lib/synthese'
import { Rich } from '../../components/AssistantPanel'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Menu, MenuContent, MenuItem, MenuLabel, MenuSeparator, MenuTrigger } from '../../components/ui/Menu'
import { toast } from '../../components/ui/toast'
import { ToggleButton } from '../../components/ui/ToggleButton'
import { Card, CardHeader } from '../../components/ui/Card'
import { Input, Select } from '../../components/ui/Field'
import { Tab, TabContent, TabList, Tabs } from '../../components/ui/Tabs'
import { tr } from '../../lib/i18n'
import { NewTabHint } from '../../components/ui/NewTabHint'

const useDocument = (id: string | null) =>
  useQuery({ queryKey: ['platform', 'suivi', id], queryFn: () => api.platform.suiviDocument(id!), enabled: !!id })

function Text({ text }: { text: string }) {
  return (
    <div className="max-h-[70vh] overflow-y-auto">
      <Rich text={readable(text)} />
    </div>
  )
}

/** Un groupe de documents (versions, études) : le plus récent d'abord, au choix dans une liste. */
function Library({ docs, label }: { docs: SuiviDocument[]; label: string }) {
  const [id, setId] = useState<string | null>(null)
  const current = id ?? docs[0]?.id ?? null
  const q = useDocument(current)
  return (
    <div className="flex flex-col gap-3">
      <Select aria-label={label} value={current ?? ''} onChange={(e) => setId(e.target.value)}>
        {docs.map((d) => (
          <option key={d.id} value={d.id}>
            {d.title}
          </option>
        ))}
      </Select>
      {q.data && <Text text={q.data.text} />}
    </div>
  )
}

/** Une puce de filtre : appuyée, elle retient sa valeur ; aucune puce appuyée vaut « tous ». */
function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <ToggleButton pressed={on} onPressedChange={() => onClick()} className="text-[length:var(--sl-text-small)]">
      {children}
    </ToggleButton>
  )
}

/** Suivi en quelques mots : une ligne par élément (docs/synthese.md), filtres en puces. */
function Synthese({ documents, commit }: { documents: SuiviDocument[]; commit?: string | null }) {
  const q = useQuery({ queryKey: ['platform', 'suivi', 'synthese'], queryFn: api.platform.suiviSynthese })
  const [types, setTypes] = useState<string[]>([])
  // Lot SA (rc.21.1) : à l'ouverture, ce qui reste à faire ; « Tout afficher » lève la limite
  const [states, setStates] = useState<string[]>(OPEN_STATES)
  const [all, setAll] = useState(false)
  const [basket, setBasket] = useState<Gesture[]>([])
  const [term, setTerm] = useState('')
  const [open, setOpen] = useState<string | null>(null)
  const opened = useDocument(open)
  const rows = q.data ?? []
  if (q.isSuccess && !rows.length) return <p className="m-0 text-muted">{tr('Aucune synthèse dans la copie du dépôt (docs/synthese.md).')}</p>
  const ids = documents.map((d) => d.id)
  const shown = filterRows(rows, { types, states, term })
  const byType = countBy(filterRows(rows, { types: [], states, term }), 'type', TYPES)
  const byState = countBy(filterRows(rows, { types, states: [], term }), 'state', STATES)
  return (
    <div className="flex flex-col gap-3">
      <Input aria-label={tr('Chercher dans la synthèse')} placeholder={tr('Chercher un mot, une version, une issue')} value={term} onChange={(e) => setTerm(e.target.value)} />
      <div role="group" aria-label={tr('Filtrer par type')} className="flex flex-wrap gap-1.5">
        {byType.map(([t, n]) => (
          <Chip key={t} on={types.includes(t)} onClick={() => setTypes(toggle(types, t))}>
            {t}
            <span className="font-data">{n}</span>
          </Chip>
        ))}
      </div>
      <div role="group" aria-label={tr('Filtrer par état')} className="flex flex-wrap gap-1.5">
        {byState.map(([s, n]) => (
          <Chip key={s} on={states.includes(s)} onClick={() => setStates(toggle(states, s))}>
            {s}
            <span className="font-data">{n}</span>
          </Chip>
        ))}
      </div>
      <p className="m-0 text-muted" aria-live="polite">{tr('{length} élément{v} sur {length2}', { length: shown.length, v: shown.length > 1 ? 's' : '', length2: rows.length })}</p>
      <ul className="m-0 flex list-none flex-col divide-y divide-line p-0">
        {page(shown, all).map((r, i) => {
          const ref = refTarget(r.ref, ids)
          const g = gestureOf(basket, r)
          return (
            <li key={`${r.type}-${r.element}-${i}`} className="flex flex-wrap items-center gap-x-2 gap-y-1 py-1.5">
              <Badge className="w-24 justify-center">{r.type}</Badge>
              <span className="min-w-0 flex-1 basis-40">{r.element}</span>
              <span className="flex items-center gap-2">
                <span className="w-24">
                  <Badge tone={stateTone(r.state)}>{r.state}</Badge>
                </span>
                <span className="w-12 font-data text-muted">{r.version !== '—' ? r.version : ''}</span>
                <span className="w-28 truncate">
                {ref.kind === 'issue' && (
                  <a href={ref.url} target="_blank" rel="noreferrer" className="font-data text-accent hover:underline">
                    {ref.label}
                    <NewTabHint />
                  </a>
                )}
                {ref.kind === 'doc' && (
                  <button type="button" onClick={() => setOpen(open === ref.id ? null : ref.id)} aria-pressed={open === ref.id} className="sl-link">
                    {ref.label}
                  </button>
                )}
                {ref.kind === 'text' && ref.label && <span className="text-muted" title={ref.label}>{ref.label.split('/').pop()}</span>}
                </span>
                <Menu>
                  <MenuTrigger asChild>
                    <button type="button" className="rounded-ui-sm px-2 text-muted hover:bg-sunken hover:text-ink" aria-label={tr('Gestes sur « {element} »', { element: r.element })}>
                      …
                    </button>
                  </MenuTrigger>
                  <MenuContent>
                    <MenuItem onSelect={() => setBasket(addGesture(basket, { kind: 'drop', row: r }))}>{tr('Écarter')}</MenuItem>
                    <MenuItem onSelect={() => setBasket(addGesture(basket, { kind: 'priority', row: r }))}>{tr('Passer en priorité')}</MenuItem>
                    <MenuSeparator />
                    <MenuLabel>{tr('Changer l’état')}</MenuLabel>
                    {STATES.filter((st) => st !== r.state).map((st) => (
                      <MenuItem key={st} onSelect={() => setBasket(addGesture(basket, { kind: 'state', row: r, state: st }))}>
                        {st}
                      </MenuItem>
                    ))}
                    {g && (
                      <>
                        <MenuSeparator />
                        <MenuItem onSelect={() => setBasket(removeGesture(basket, r))}>{tr('Retirer du panier')}</MenuItem>
                      </>
                    )}
                  </MenuContent>
                </Menu>
              </span>
              {g && (
                <span className="basis-full pl-26 text-[length:var(--sl-text-small)] text-accent">
                  {g.kind === 'drop' ? tr('À écarter') : g.kind === 'priority' ? tr('À passer en priorité') : tr('À passer à « {state} »', { state: g.state })}
                </span>
              )}
            </li>
          )
        })}
      </ul>
      {shown.length > page(shown, all).length && (
        <div>
          <Button size="sm" variant="ghost" onClick={() => setAll(true)}>{tr('Tout afficher ({length})', { length: shown.length })}</Button>
        </div>
      )}
      {basket.length > 0 && (
        <section className="flex flex-wrap items-center gap-2 rounded-ui-sm bg-sunken px-3 py-2" aria-label={tr('Panier de changements')}>
          <span className="min-w-0 flex-1">
            {tr('{length} changement{v} à faire appliquer par une session. Rien n’est modifié ici : le dépôt reste la seule source.', { length: basket.length, v: basket.length > 1 ? 's' : '' })}
          </span>
          <Button size="sm" variant="primary" onClick={() => void navigator.clipboard?.writeText(basketMarkdown(basket, commit)).then(() => toast.success(tr('Copié')))}>
            {tr('Copier pour la session')}
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setBasket([])}>{tr('Vider')}</Button>
        </section>
      )}
      {open && opened.data && (
        <section className="flex flex-col gap-2 border-t border-line pt-3" aria-label={opened.data.title}>
          <div className="flex items-center justify-between gap-2">
            <h3 className="m-0 text-[length:var(--sl-text)] font-semibold">{opened.data.title}</h3>
            <button type="button" className="sl-link" onClick={() => setOpen(null)}>{tr('Fermer')}</button>
          </div>
          <Text text={opened.data.text} />
        </section>
      )}
    </div>
  )
}

/**
 * Suivi interne, pour l'opérateur : une copie en lecture seule des documents du dépôt, qui reste la
 * seule source. Distinct de la feuille de route publiée aux organisations.
 */
export function ConsoleSuivi() {
  const q = useQuery({ queryKey: ['platform', 'suivi'], queryFn: api.platform.suivi })
  const [term, setTerm] = useState('')
  const docs = q.data?.documents ?? []
  const follow = useDocument(docs.some((d) => d.id === 'reste-a-faire') ? 'reste-a-faire' : null)
  const road = useDocument(docs.some((d) => d.id === 'feuille-de-route') ? 'feuille-de-route' : null)
  const features = useDocument(docs.some((d) => d.id === 'fonctionnalites') ? 'fonctionnalites' : null)
  const copy = q.data?.commit
  return (
    <Card>
      <CardHeader
        title={tr('Suivi interne')}
        subtitle={copy ? tr('Lecture seule. Copie du dépôt : commit {copy}, {v}. Ce qui a changé depuis n’y figure pas.', { copy, v: q.data?.copied_at ? day(q.data.copied_at) : tr('date inconnue') }) : tr('Lecture seule, pour l’équipe d’exploitation.')}
      />
      {!copy && <p className="m-0 px-5 pb-4 text-muted">{tr('Aucune copie du dépôt sur ce serveur (deploy/ovh/copier-suivi.sh).')}</p>}
      {!!copy && (
        <div className="border-t border-line px-5 py-3">
          <Tabs defaultValue="synthese">
            <TabList label={tr('Suivi interne')}>
              <Tab value="synthese">{tr('Synthèse')}</Tab>
              <Tab value="suspens">{tr('En suspens')}</Tab>
              <Tab value="route">{tr('Ce qui vient')}</Tab>
              <Tab value="versions">{tr('Versions')}</Tab>
              <Tab value="etudes">{tr('Études')}</Tab>
              <Tab value="fonctions">{tr('Fonctions')}</Tab>
            </TabList>
            <TabContent value="synthese" className="pt-3">
              <Synthese documents={docs} commit={copy} />
            </TabContent>
            <TabContent value="suspens" className="flex flex-col gap-4 pt-3">
              <section>
                <h3 className="m-0 mb-1 text-[length:var(--sl-text)] font-semibold">{tr('Attend la prochaine version')}</h3>
                {q.data?.pending.length ? (
                  <ul className="m-0 flex list-disc flex-col gap-1 pl-5">
                    {q.data.pending.map((line, i) => (
                      <li key={i}>{line}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="m-0 text-muted">{tr('Rien depuis la dernière version.')}</p>
                )}
              </section>
              {follow.data && <Text text={section(follow.data.text, tr('Ce qui vous revient'))} />}
            </TabContent>
            <TabContent value="route" className="pt-3">
              {road.data && <Text text={road.data.text} />}
            </TabContent>
            <TabContent value="versions" className="pt-3">
              <Library docs={docs.filter((d) => d.group === 'versions')} label={tr('Version')} />
            </TabContent>
            <TabContent value="etudes" className="pt-3">
              <Library docs={docs.filter((d) => d.group === 'etudes')} label={tr('Étude')} />
            </TabContent>
            <TabContent value="fonctions" className="flex flex-col gap-3 pt-3">
              <Input aria-label={tr('Chercher une fonction')} placeholder={tr('Chercher une fonction, ou « Pas encore »')} value={term} onChange={(e) => setTerm(e.target.value)} />
              {features.data && <Text text={sectionsWith(features.data.text, term)} />}
            </TabContent>
          </Tabs>
        </div>
      )}
    </Card>
  )
}
