import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState, type KeyboardEvent } from 'react'

import { api, type AssistantKind, type ChangeProposal, type AssistantTurn, type WebProposal } from '../api'
import { blocks, documentTitle, expertExamples, isDocument, pageLabel, presets, projectOf, pushTurn, screenQuestion, sourcesOf, viewOf, type Inline } from '../lib/assistant'
import { useMediaQuery } from '../lib/breakpoint'
import { cn } from '../lib/cn'
import { inertSiblings } from '../lib/inert'
import type { Route } from '../lib/router'
import { useMe } from '../lib/session'
import { AssistantClosed } from './AssistantClosed'
import { ExpertPicker } from './ExpertPicker'
import { RenderPane, type RenderedDoc } from './RenderPane'
import { Badge } from './ui/Badge'
import { Button } from './ui/Button'
import { Textarea } from './ui/Field'
import { toast } from './ui/toast'
import { tr } from '../lib/i18n'
import { scrollBehavior } from '../lib/motion'

export const aiStatusQuery = { queryKey: ['ai-status'], queryFn: api.ai.status, staleTime: 60_000 }

interface Exchange {
  question: AssistantTurn
  answer?: { text: string; sources: string[]; proposals: (ChangeProposal | WebProposal)[]; truncated?: boolean }
  error?: string
}

/** Le panneau couvre l'écran sous 768 px de large ou 576 px de haut (classes du panneau, plus bas). */
const ASSISTANT_FULL_SCREEN_QUERY = '(width < 48rem), (height < 36rem)'

/** Ouvre l'assistant depuis n'importe quel écran (bouton « Expliquer », palette…). */
export function openAssistant(kind: AssistantKind = 'general', question?: string) {
  window.dispatchEvent(new CustomEvent('setline:assistant', { detail: { kind, question } }))
}

/**
 * Assistant (lot L10) : il agit avec l'identité de la personne et ne lit que ce qu'elle peut lire.
 * La conversation reste dans l'onglet : rien n'est gardé côté serveur, rien n'est partagé.
 */
export function AssistantPanel({ route }: { route: Route }) {
  const me = useMe().data
  const status = useQuery({ ...aiStatusQuery, enabled: Boolean(me) })
  const [open, setOpen] = useState(false)
  // Experts (rc.14) : chargés à l'ouverture seulement, et seulement si l'IA est active
  const experts = useQuery({
    queryKey: ['ai-experts'],
    queryFn: api.ai.experts,
    enabled: Boolean(me) && open && Boolean(status.data?.enabled),
    staleTime: 60_000,
  })
  const [expert, setExpert] = useState('')
  const [rendered, setRendered] = useState<RenderedDoc | null>(null)
  const [kind, setKind] = useState<AssistantKind>('general')
  const [draft, setDraft] = useState('')
  const [exchanges, setExchanges] = useState<Exchange[]>([])
  const [history, setHistory] = useState<AssistantTurn[]>([])
  const [applied, setApplied] = useState<Set<string>>(new Set())
  const scroller = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLTextAreaElement>(null)
  const panel = useRef<HTMLElement>(null)
  // Clavier (RGAA 12.8, 0.9.1) : à la fermeture, le focus revient à ce qui a ouvert le panneau
  const opener = useRef<HTMLElement | null>(null)
  const close = () => {
    setOpen(false)
    const to = opener.current
    opener.current = null
    // Bouton d'ouverture disparu (écran changé) : repli sur le contenu principal
    setTimeout(() => (to?.isConnected ? to : document.getElementById('contenu'))?.focus(), 0)
  }
  // Plein écran (téléphone, ou écran bas), RGAA 12.8 (0.9.2) : ce que le panneau cache devient
  // inerte, Tab ne l'atteint plus ; le document de l'assistant, ouvert par-dessus, reste atteignable
  const fullScreen = useMediaQuery(ASSISTANT_FULL_SCREEN_QUERY)
  useEffect(() => {
    if (!open || !fullScreen || !panel.current) return
    return inertSiblings(panel.current, (el) => el.hasAttribute('data-render-pane'))
  }, [open, fullScreen])
  const qc = useQueryClient()

  // Changer de personne efface la conversation : rien ne passe d'un compte à l'autre
  const userId = me?.user.id
  useEffect(() => {
    setExchanges([])
    setHistory([])
    setApplied(new Set())
    setExpert('')
    setRendered(null)
  }, [userId])

  useEffect(() => {
    const onOpen = (e: Event) => {
      // Sans précision (bouton de la barre du haut au téléphone), le panneau s'ouvre tel quel
      const detail = (e as CustomEvent<{ kind: AssistantKind; question?: string } | null>).detail
      if (document.activeElement instanceof HTMLElement && !document.activeElement.closest('[data-assistant-panel]')) opener.current = document.activeElement
      setOpen(true)
      if (detail?.kind) {
        setKind(detail.kind)
        setDraft(detail.question ?? presets.find((p) => p.kind === detail.kind)?.prompt ?? '')
      }
      // Sans zone de saisie (assistant non activé), le focus va au panneau : Échap le ferme
      setTimeout(() => (input.current ?? panel.current)?.focus(), 50)
    }
    window.addEventListener('setline:assistant', onOpen)
    return () => window.removeEventListener('setline:assistant', onOpen)
  }, [])

  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: scrollBehavior() })
  }, [exchanges])

  const ask = useMutation({
    mutationFn: ({ question, web }: { question: string; web?: string }) =>
      api.ai.ask({
        assistant: kind,
        question,
        history,
        context: { page: pageLabel(route), project_id: projectOf(route), view: viewOf(route) },
        expert: expert || null,
        web_query: web ?? null,
      }),
    onMutate: ({ question }) => setExchanges((xs) => [...xs, { question: { role: 'user', text: question } }]),
    onSuccess: (answer, { question }) => {
      setExchanges((xs) =>
        xs.map((x, i) =>
          i === xs.length - 1 ? { ...x, answer: { text: answer.answer, sources: sourcesOf(answer.tools_used), proposals: answer.proposals, truncated: Boolean(answer.truncated) } } : x,
        ),
      )
      setHistory((h) => pushTurn(pushTurn(h, { role: 'user', text: question }), { role: 'assistant', text: answer.answer }))
      qc.invalidateQueries({ queryKey: ['ai-status'] }) // questions restantes
    },
    onError: (e: Error) => setExchanges((xs) => xs.map((x, i) => (i === xs.length - 1 ? { ...x, error: e.message } : x))),
  })

  // Validation (rc.23) : une proposition ou le lot, revérifié par le serveur avec vos droits
  const [refusals, setRefusals] = useState<Record<string, string>>({})
  const validate = useMutation({
    mutationFn: (ps: ChangeProposal[]) => api.ai.apply(ps.map((p) => ({ kind: p.kind, args: p.args, versions: p.versions, expires_at: p.expires_at }))),
    onSuccess: (result, ps) => {
      if (result.applied) {
        setApplied((s) => { const n = new Set(s); ps.forEach((p) => n.add(proposalKey(p))); return n })
        setRefusals((r) => { const n = { ...r }; ps.forEach((p) => delete n[proposalKey(p)]); return n })
        qc.invalidateQueries() // planning, séances, risques… : tout ce que le lot a pu changer
        toast.success(ps.length > 1 ? tr('{n} changements validés', { n: ps.length }) : tr('Changement validé'))
        return
      }
      setRefusals((r) => { const n = { ...r }; result.lines.forEach((l) => { n[proposalKey(ps[l.index])] = l.reason ?? '' }); return n })
      toast.error(tr('Rien n’a été écrit : voyez la raison sous chaque proposition'))
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const send = () => {
    const q = draft.trim()
    if (!q || ask.isPending) return
    setDraft('')
    ask.mutate({ question: q })
  }
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey || !e.shiftKey)) {
      e.preventDefault()
      send()
    }
    // Un document affiché (RenderPane) se ferme seul par Échap : le panneau reste ouvert
    if (e.key === 'Escape' && !rendered) {
      e.stopPropagation()
      close()
    }
  }
  const reset = () => {
    setExchanges([])
    setHistory([])
    setApplied(new Set())
    setRefusals({})
  }

  if (!me) return null
  const s = status.data
  const preset = presets.find((p) => p.kind === kind)
  const projectContext = projectOf(route)
  const expertList = experts.data ?? []
  const chosen = expertList.find((e) => e.id === expert)

  return (
    <>
      {/* L'assistant s'ouvre depuis la barre latérale, ou la barre du haut au téléphone (rc.17) :
          plus de bouton flottant, qui recouvrait les actions du contenu */}
      {open && (
        <aside
          data-assistant-panel
          ref={panel}
          tabIndex={-1}
          aria-label={tr('Assistant')}
          onKeyDown={(e) => {
            if (e.key === 'Escape' && !e.defaultPrevented && !rendered) close()
          }}
          className={cn(
            'sl-pop fixed inset-0 z-60 flex flex-col border-line bg-surface text-ink shadow-pop',
            // Plein écran (téléphone, ou écran bas : téléphone en paysage) : au-dessus du clavier,
            // hors de l'encoche sur les côtés
            'top-[var(--sl-visual-top,0px)] bottom-[var(--sl-keyboard-inset,0px)] pl-[var(--sl-safe-left)] pr-[var(--sl-safe-right)]',
            // Fenêtre de 420 px à droite dès 768 px de large et 576 px de haut (panel « après » et essais
            // du propriétaire 0.7.4 : en paysage, un téléphone est large mais trop bas pour une fenêtre)
            '[@media(width>=48rem)_and_(height>=36rem)]:left-auto [@media(width>=48rem)_and_(height>=36rem)]:right-4 [@media(width>=48rem)_and_(height>=36rem)]:w-[420px] [@media(width>=48rem)_and_(height>=36rem)]:rounded-ui [@media(width>=48rem)_and_(height>=36rem)]:border [@media(width>=48rem)_and_(height>=36rem)]:px-0',
            // Tablette : au-dessus de la barre du bas ou du clavier ; bureau : comme avant
            '[@media(48rem<=width<64rem)_and_(height>=36rem)]:top-[calc(var(--sl-visual-top,0px)+1rem)] [@media(48rem<=width<64rem)_and_(height>=36rem)]:bottom-[max(calc(var(--sl-keyboard-inset,0px)+1rem),calc(var(--sl-tabbar-h)+var(--sl-safe-bottom)+1rem))]',
            '[@media(width>=64rem)_and_(height>=36rem)]:top-4 [@media(width>=64rem)_and_(height>=36rem)]:bottom-20',
            // Écran bas : tout le panneau défile, la zone de texte comprise, plutôt que d'être coupé
            '[@media(height<36rem)]:overflow-y-auto',
          )}
        >
          <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-3 pt-[calc(0.75rem+var(--sl-safe-top))] [@media(width>=48rem)_and_(height>=36rem)]:pt-3">
            <div className="flex min-w-0 flex-col">
              <h2 className="m-0 flex items-center gap-2 text-[length:var(--sl-card-title)] font-display-style">
                <Spark />{' '}{tr('Assistant')}</h2>
              {s?.enabled && (
                <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Ne voit que ce que vous voyez')}</span>
              )}
            </div>
            <div className="flex items-center gap-1">
              {exchanges.length > 0 && (
                <Button size="sm" variant="ghost" onClick={reset}>{tr('Effacer')}</Button>
              )}
              {/* Fermer : bouton carré commun, 44 px sous 1024 px (panel « après » 0.7.4) */}
              <Button size="icon" variant="ghost" onClick={close} aria-label={tr('Fermer l\'assistant')}>
                <svg aria-hidden="true" viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
                  <path d="M4 4l8 8M12 4l-8 8" />
                </svg>
              </Button>
            </div>
          </header>

          {!s ? (
            <p className="m-0 p-4 text-muted">{tr('Chargement…')}</p>
          ) : s.reserved ? (
            <AssistantClosed cause={s.reserved_cause} />
          ) : !s.enabled ? (
            <div className="flex flex-col gap-3 p-4">
              <p className="m-0">{tr('L’IA n’est pas activée pour votre organisation.')}</p>
              <p className="m-0 text-muted">{tr('Tout Setlines reste disponible sans elle : l’aide, la visite guidée, la vérification des données et les projections calculées.')}</p>
              <div className="flex flex-wrap gap-2">
                {me.is_admin && (
                  <a className="font-semibold" href="#/parametrage?onglet=ia" onClick={() => setOpen(false)}>{tr('Choisir un fournisseur d’IA')}</a>
                )}
                <a href="#/aide" onClick={() => setOpen(false)}>{tr('Ouvrir l’aide')}</a>
              </div>
            </div>
          ) : (
            <>
              <div className="flex flex-wrap gap-1.5 border-b border-line px-4 py-2.5">
                {presets.map((p) => (
                  <button
                    key={p.kind}
                    type="button"
                    disabled={p.project && !projectContext}
                    title={p.project && !projectContext ? tr('Ouvrez d’abord un projet') : undefined}
                    onClick={() => {
                      setKind(p.kind)
                      setDraft(p.prompt)
                      input.current?.focus()
                    }}
                    className={cn(
                      'rounded-full border px-2.5 py-1 text-[length:var(--sl-text-small)] transition-colors disabled:opacity-40',
                      kind === p.kind ? 'border-accent bg-accent-soft text-accent' : 'border-line text-muted hover:text-ink',
                    )}
                  >
                    {p.label}
                  </button>
                ))}
              </div>

              {expertList.length > 0 && <ExpertPicker experts={expertList} value={expert} onChange={setExpert} />}

              <div ref={scroller} className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-4 py-4 [@media(height<36rem)]:min-h-40 [@media(height<36rem)]:flex-none [@media(height<36rem)]:overflow-visible">
                {exchanges.length === 0 && (
                  <div className="flex flex-col gap-2 text-muted">
                    <p className="m-0">
                      {chosen
                        ? tr('L’expert {name} répond avec vos données et son référentiel : {description}', { name: chosen.name, description: chosen.description })
                        : tr('Posez une question sur vos projets, ou choisissez une rédaction ci-dessus.')}
                    </p>
                    {chosen && expertExamples[chosen.id] ? (
                      <div className="flex flex-col gap-1.5">
                        {expertExamples[chosen.id].map((q) => (
                          <button
                            key={q}
                            type="button"
                            onClick={() => {
                              setDraft(q)
                              input.current?.focus()
                            }}
                            className="rounded-ui-sm border border-line px-3 py-1.5 text-left text-ink hover:border-accent"
                          >
                            {q}
                          </button>
                        ))}
                      </div>
                    ) : (
                      <>
                      {screenQuestion(route) && (
                        <button
                          type="button"
                          onClick={() => {
                            setKind('general')
                            setDraft(screenQuestion(route) ?? '')
                            input.current?.focus()
                          }}
                          className="rounded-ui-sm border border-accent bg-accent-soft px-3 py-1.5 text-left text-ink hover:border-accent"
                        >
                          <span className="block text-[length:var(--sl-text-min)] text-muted">{tr('Sur cet écran')}</span>
                          {screenQuestion(route)}
                        </button>
                      )}
                      <ul className="m-0 flex flex-col gap-1 pl-4">
                        <li>{tr('Quels projets sont en grosse mer, et pourquoi ?')}</li>
                        <li>{tr('Quelles échéances dans les quinze jours ?')}</li>
                        <li>{tr('Qu’est-ce qui bloque sur ce projet ?')}</li>
                      </ul>
                      </>
                    )}
                    {s.remote && (
                      <p className="m-0 mt-2 rounded-ui-sm bg-sunken px-3 py-2 text-[length:var(--sl-text-small)]">{tr('Vos questions et les données lues pour y répondre (dans la limite de vos droits) sont envoyées au fournisseur d’IA choisi par votre organisation.')}</p>
                    )}
                  </div>
                )}
                {exchanges.map((x, i) => (
                  <div key={i} className="flex flex-col gap-2">
                    <div className="self-end rounded-ui-sm bg-accent-soft px-3 py-2 text-ink">{x.question.text}</div>
                    {x.error ? (
                      <div className="rounded-ui-sm border border-rough/40 px-3 py-2 text-rough">{x.error}</div>
                    ) : !x.answer ? (
                      <div className="flex items-center gap-2 text-muted">
                        <span className="sl-dots" aria-hidden="true" />{' '}{tr('{v} lit vos données…', { v: chosen ? tr('L’expert {name}', { name: chosen.name }) : tr('L’assistant') })}</div>
                    ) : (
                      <div className="flex flex-col gap-2">
                        <Rich text={x.answer.text} />
                        {x.answer.truncated && (
                          <p className="m-0 rounded-ui-sm border border-swell/50 bg-swell/10 px-3 py-1.5 text-[length:var(--sl-text-small)]">
                            {tr('Réponse coupée : elle a atteint la longueur maximale. Demandez « la suite » ou posez une question plus précise.')}
                          </p>
                        )}
                        <div className="flex flex-wrap items-center gap-2 text-[length:var(--sl-text-min)] text-muted">
                          {x.answer.sources.length > 0 && <span>{tr('Lu : {join}', { join: x.answer.sources.join(' · ') })}</span>}
                          <button
                            type="button"
                            className="text-muted underline hover:text-ink"
                            onClick={() => navigator.clipboard?.writeText(x.answer!.text).then(() => toast.success(tr('Copié')))}
                          >{tr('Copier')}</button>
                          {isDocument(x.answer.text) && (
                            <button
                              type="button"
                              className="font-semibold text-accent underline"
                              onClick={() => setRendered({ title: documentTitle(x.answer!.text, x.question.text), text: x.answer!.text })}
                            >{tr('Ouvrir en document')}</button>
                          )}
                        </div>
                        {x.answer.proposals.map((p) => {
                          if ('type' in p && p.type === 'web_search') {
                            const launched = applied.has(`web:${p.query}`)
                            return (
                              <div key={`web:${p.query}`} className="flex flex-col gap-2 rounded-ui-sm border border-line bg-bg px-3 py-2.5">
                                <Badge tone="accent">{tr('Recherche web proposée')}</Badge>
                                <span className="font-semibold">« {p.query} »</span>
                                {p.reason && <span className="text-[length:var(--sl-text-small)] text-muted">{p.reason}</span>}
                                <span className="text-[length:var(--sl-text-min)] text-muted">{tr('Seuls ces mots-clés partent sur le web ; la recherche est tracée au journal.')}</span>
                                <div>
                                  <Button
                                    size="sm"
                                    variant={launched ? 'ghost' : 'secondary'}
                                    disabled={launched || ask.isPending}
                                    onClick={() => {
                                      setApplied((s) => new Set(s).add(`web:${p.query}`))
                                      ask.mutate({ question: tr('Recherche web acceptée : {query}', { query: p.query }), web: p.query })
                                    }}
                                  >
                                    {launched ? tr('Recherche lancée') : tr('Lancer la recherche')}
                                  </Button>
                                </div>
                              </div>
                            )
                          }
                          const done = applied.has(proposalKey(p))
                          const refused = refusals[proposalKey(p)]
                          return (
                            <div key={proposalKey(p)} className="flex flex-col gap-2 rounded-ui-sm border border-line bg-bg px-3 py-2.5">
                              <div className="flex flex-wrap items-center gap-2">
                                <Badge tone="accent">{p.label}</Badge>
                                <span className="text-muted">{p.project_name}</span>
                              </div>
                              <span className="font-semibold">{p.summary}</span>
                              {p.effects.length > 0 && (
                                <ul className="m-0 flex list-disc flex-col gap-0.5 pl-5 text-[length:var(--sl-text-small)] text-muted">
                                  {p.effects.slice(0, 8).map((e) => <li key={e}>{e}</li>)}
                                  {p.effects.length > 8 && <li>{tr('… et {n} autre(s) effet(s)', { n: p.effects.length - 8 })}</li>}
                                </ul>
                              )}
                              {refused && <span className="text-[length:var(--sl-text-small)] text-rough">{refused}</span>}
                              <div>
                                <Button size="sm" variant={done ? 'ghost' : 'secondary'} disabled={done || validate.isPending} onClick={() => validate.mutate([p])}>
                                  {done ? tr('Validé') : tr('Valider')}
                                </Button>
                              </div>
                            </div>
                          )
                        })}
                        {(() => {
                          const pending = x.answer.proposals.filter((p): p is ChangeProposal => p.type === 'change' && !applied.has(proposalKey(p)))
                          return pending.length > 1 ? (
                            <div className="flex flex-wrap items-center gap-2">
                              <Button size="sm" variant="secondary" disabled={validate.isPending} onClick={() => validate.mutate(pending)}>
                                {tr('Tout valider ({n})', { n: pending.length })}
                              </Button>
                              <span className="text-[length:var(--sl-text-min)] text-muted">{tr('Le lot est écrit en entier, ou pas du tout.')}</span>
                            </div>
                          ) : null
                        })()}
                      </div>
                    )}
                  </div>
                ))}
              </div>

              <div className="flex flex-col gap-2 border-t border-line p-3 pb-[calc(0.75rem+var(--sl-safe-bottom))] [@media(width>=48rem)_and_(height>=36rem)]:pb-3">
                {preset?.project && projectContext && <span className="text-[length:var(--sl-text-min)] text-muted">{tr('Sur le projet ouvert à l’écran')}</span>}
                <Textarea
                  ref={input}
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={onKey}
                  rows={3}
                  maxLength={4000}
                  placeholder={tr('Votre question…')}
                  aria-label={tr('Votre question')}
                  className="resize-none"
                />
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[length:var(--sl-text-min)] text-muted">
                    {s.questions_left != null
                      ? tr('{questions_left} question{v} restante{v2} aujourd’hui', { questions_left: s.questions_left, v: s.questions_left > 1 ? 's' : '', v2: s.questions_left > 1 ? 's' : '' })
                      : s.month_left != null
                        ? tr('{month_left} question{v} restante{v2} ce mois-ci', { month_left: s.month_left, v: s.month_left > 1 ? 's' : '', v2: s.month_left > 1 ? 's' : '' })
                        : tr('Entrée pour envoyer · Maj+Entrée pour aller à la ligne')}
                  </span>
                  <Button variant="primary" size="sm" disabled={!draft.trim() || ask.isPending} onClick={send}>{tr('Envoyer la question')}</Button>
                </div>
              </div>
            </>
          )}
        </aside>
      )}
      {open && rendered && <RenderPane doc={rendered} onClose={() => setRendered(null)} />}
    </>
  )
}

const proposalKey = (p: ChangeProposal) => `${p.kind}:${JSON.stringify(p.args)}`

function Parts({ parts }: { parts: Inline[] }) {
  return (
    <>
      {parts.map((p, i) =>
        p.href ? (
          <a key={i} href={p.href} className="font-semibold">
            {p.text}
          </a>
        ) : p.strong ? (
          <strong key={i}>{p.text}</strong>
        ) : p.em ? (
          <em key={i}>{p.text}</em>
        ) : (
          <span key={i}>{p.text}</span>
        ),
      )}
    </>
  )
}

/** Réponse mise en forme sans HTML : titres, paragraphes, listes, gras. */
export function Rich({ text }: { text: string }) {
  return (
    <div className="flex flex-col gap-2 leading-relaxed">
      {blocks(text).map((b, i) =>
        b.kind === 'heading' ? (
          <h3 key={i} className="m-0 text-[length:var(--sl-text)] font-semibold">
            <Parts parts={b.parts} />
          </h3>
        ) : b.kind === 'table' ? (
          <div key={i} role="region" tabIndex={0} aria-label={tr('Tableau de la réponse, défilant')} className="overflow-x-auto">
            <table className="w-full border-collapse text-[length:var(--sl-text-small)]">
              <caption className="sr-only">{tr('Tableau de la réponse')}</caption>
              <thead>
                <tr>
                  {b.head.map((c, j) => (
                    <th key={j} className="border border-line bg-sunken px-2 py-1 text-left font-semibold">
                      <Parts parts={c} />
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {b.rows.map((r, j) => (
                  <tr key={j}>
                    {r.map((c, k) => (
                      <td key={k} className="border border-line px-2 py-1 align-top">
                        <Parts parts={c} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : b.kind === 'list' ? (
          <ul key={i} className="m-0 flex list-disc flex-col gap-1 pl-5">
            {b.items.map((item, j) => (
              <li key={j}>
                <Parts parts={item} />
              </li>
            ))}
          </ul>
        ) : (
          <p key={i} className="m-0">
            <Parts parts={b.parts} />
          </p>
        ),
      )}
    </div>
  )
}

export function Spark() {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
      <path d="M10 2.5v3M10 14.5v3M2.5 10h3M14.5 10h3" />
      <path d="M10 6.5c.6 2 1.5 2.9 3.5 3.5-2 .6-2.9 1.5-3.5 3.5-.6-2-1.5-2.9-3.5-3.5 2-.6 2.9-1.5 3.5-3.5z" />
    </svg>
  )
}
