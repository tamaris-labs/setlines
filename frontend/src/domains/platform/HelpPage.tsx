import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'

import { api } from '../../api'
import { openAssistant, aiStatusQuery, Rich } from '../../components/AssistantPanel'
import { onboardingQuery, startTour } from '../../components/Tour'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { FoldList } from '../../components/ui/Fold'
import { Card, CardHeader } from '../../components/ui/Card'
import { Input } from '../../components/ui/Field'
import { NewTabHint } from '../../components/ui/NewTabHint'
import { UI_BUILD, UI_BUILT_AT, sameBuild } from '../../lib/build'
import { cn } from '../../lib/cn'
import { isShown, onlyShown, useHidden } from '../../lib/modules'
import { useMe } from '../../lib/session'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { lang, locale, tr } from '../../lib/i18n'
import { hashParam } from '../../lib/router'
import { followStep } from '../../lib/stepLink'
import { toast } from '../../components/ui/toast'
import { SizeStep } from './SizeStep'

/** Premiers pas : la liste d'étapes de mon profil, cochée d'après ce que j'ai déjà fait. */
export function OnboardingCard({ compact = false }: { compact?: boolean }) {
  const qc = useQueryClient()
  const query = useQuery(onboardingQuery)
  const update = useMutation({
    mutationFn: api.onboarding.update,
    onSuccess: (o) => qc.setQueryData(['onboarding'], o),
  })
  const me = useMe().data
  const hidden = useHidden(me)
  const o = query.data
  // Taille et secteur d'abord, au premier démarrage d'une installation (0.6.0, P1)
  if (!o || (compact && o.dismissed)) return <SizeStep />
  // Étapes d'un module masqué retirées, comme le menu (audit du 30 octobre, A05)
  const steps = onlyShown(o.steps, hidden)
  const done = steps.filter((s) => s.done).length
  if (compact && (steps.length === 0 || done === steps.length)) return <SizeStep />

  return (
    <>
    <SizeStep />
    <Card>
      <CardHeader
        title={tr('Premiers pas')}
        subtitle={tr('{done} sur {length} · adaptés à votre profil', { done, length: steps.length })}
        mobileSubtitle
        actions={
          compact ? (
            <Button size="sm" variant="ghost" onClick={() => update.mutate({ dismissed: true })}>{tr('Masquer')}</Button>
          ) : (
            <Button size="sm" variant="secondary" onClick={startTour}>{tr('Relancer la visite guidée')}</Button>
          )
        }
      />
      <div className="h-1.5 bg-sunken">
        <div className="h-full bg-calm transition-[width]" style={{ width: `${(100 * done) / Math.max(steps.length, 1)}%` }} />
      </div>
      {/* Sur l'accueil au téléphone (retour du 1er novembre) : la prochaine étape, les autres sur demande */}
      <FoldList
        className="m-0 flex list-none flex-col p-0"
        limit={compact ? 1 : Infinity}
        desktopLimit={compact ? 2 : undefined}
        items={compact ? [...steps.filter((s) => !s.done), ...steps.filter((s) => s.done)] : steps}
        row={(s) => (
          <li key={s.id} className="flex items-start gap-3 border-b border-line px-5 py-3 last:border-b-0">
            <input
              type="checkbox"
              className="mt-1"
              checked={s.done}
              aria-label={tr('{title} : fait', { title: tr(s.title) })}
              onChange={(e) => update.mutate({ step: s.id, done: e.target.checked })}
            />
            <div className="flex min-w-0 flex-1 flex-col">
              <span className={cn('font-semibold', s.done && 'text-muted line-through')}>{tr(s.title)}</span>
              <span className="text-muted">{tr(s.body)}</span>
            </div>
            {s.link && !s.done && (
              <a
                href={s.link}
                className="shrink-0 text-[length:var(--sl-text-small)]"
                onClick={(e) => {
                  // Lien vers l'écran déjà affiché (retour du 05/12) : défiler, ou le dire
                  const done = followStep(s.link!)
                  if (done === 'navigate') return
                  e.preventDefault()
                  if (done === 'here') toast.info(tr('Vous y êtes : {body}', { body: tr(s.body) }))
                }}
              >
                {tr('Y aller')}
              </a>
            )}
          </li>
        )}
      />
      {!compact && o.dismissed && (
        <div className="border-t border-line px-5 py-3">
          <Button size="sm" variant="ghost" onClick={() => update.mutate({ dismissed: false })}>{tr('Réafficher sur mon tableau de bord')}</Button>
        </div>
      )}
    </Card>
    </>
  )
}

/** Aide : articles courts, cherchables sans IA ; l'assistant en relais s'il est activé. */
export function HelpPage() {
  const [q, setQ] = useState('')
  // Le « ? » d'un écran ouvre l'aide sur son article (F12) : « #/aide?article=peak »
  const [openId, setOpenId] = useState<string | null>(hashParam('article') ?? 'demarrer')
  const scrolled = useRef(false)
  useEffect(() => {
    const onHash = () => {
      const id = hashParam('article')
      if (id) {
        setOpenId(id)
        scrolled.current = false
      }
    }
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])
  // En anglais, les articles (écrits en français par le serveur) sont traduits ici et cherchés dans
  // leur traduction, pas sur le serveur (lot PE)
  const english = lang() === 'en'
  const articles = useQuery({
    queryKey: ['help', english ? '' : q.trim()],
    queryFn: () => api.help(english ? '' : q.trim()),
    select: (list) => {
      const out = list.map((a) => ({ ...a, title: tr(a.title), body: tr(a.body) }))
      if (!english || !q.trim()) return out
      const words = q.trim().toLowerCase().split(/\s+/)
      return out.filter((a) => words.every((w) => `${a.title} ${a.body}`.toLowerCase().includes(w)))
    },
  })
  const ai = useQuery(aiStatusQuery)
  const health = useQuery({ queryKey: ['health'], queryFn: api.health, staleTime: 300_000 })
  const hidden = useHidden(useMe().data)
  // Articles d'un module masqué retirés de la liste et de la recherche (audit A05)
  const shown = articles.data ? onlyShown(articles.data, hidden) : undefined
  // Une fois la liste affichée, l'article demandé par le « ? » se place en haut
  useEffect(() => {
    const id = hashParam('article')
    if (!id || scrolled.current || !shown) return
    const el = document.getElementById(`aide-${id}`)
    if (el) {
      scrolled.current = true
      el.scrollIntoView?.({ block: 'start' })
    }
  }, [shown, openId])

  return (
    <div className="flex flex-col gap-5">
      <ScreenHeader title={tr('Aide')} note={tr('Des réponses courtes, une visite guidée, et la vérification de vos données. Tout fonctionne sans IA.')} />

      <OnboardingCard />

      <Card>
        <CardHeader
          title={tr('Articles')}
          actions={
            ai.data?.enabled ? (
              <Button size="sm" variant="secondary" onClick={() => openAssistant('general', q.trim() ? tr('Comment faire : {trim} ?', { trim: q.trim() }) : '')}>{tr('Demander à l’assistant')}</Button>
            ) : undefined
          }
        />
        <div className="border-b border-line px-5 py-3">
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={tr('Chercher : météo, comité de pilotage, Gantt, arbitrage…')} aria-label={tr('Chercher dans l’aide')} />
        </div>
        {shown?.length === 0 && <p className="m-0 px-5 py-4 text-muted">{tr('Rien trouvé pour « {q} ». Essayez un autre mot.', { q })}</p>}
        <ul className="m-0 flex list-none flex-col p-0">
          {shown?.map((a) => {
            const open = openId === a.id || Boolean(q.trim())
            return (
              <li key={a.id} id={`aide-${a.id}`} className="border-b border-line last:border-b-0">
                <button
                  type="button"
                  aria-expanded={open}
                  onClick={() => setOpenId(openId === a.id ? null : a.id)}
                  className="flex w-full items-center justify-between gap-3 px-5 py-3 text-left font-semibold hover:bg-sunken"
                >
                  {a.title}
                  <span className="text-muted" aria-hidden="true">
                    {open ? '−' : '+'}
                  </span>
                </button>
                {open && (
                  <div className="flex flex-col gap-2 px-5 pb-4">
                    <Rich text={a.body} />
                    {a.link && (
                      <a href={a.link} className="text-[length:var(--sl-text-small)]">{tr('Ouvrir l’écran')}</a>
                    )}
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      </Card>

      {/* Taille Équipe : la gouvernance coupée emporte Qualité des données (P11) */}
      {isShown('#/qualite', hidden) && (
        <Card className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
          <div className="flex flex-col gap-0.5">
            <span className="font-semibold">{tr('Qualité des données')}</span>
            <span className="text-muted">{tr('Ce qui manque ou se contredit dans les projets que vous voyez.')}</span>
          </div>
          <a href="#/qualite" className="font-semibold">{tr('Vérifier mes données')}</a>
        </Card>
      )}

      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('L’assistant')}{' '}{ai.data?.enabled ? <Badge tone="calm">{tr('activé')}</Badge> : <Badge>{tr('non activé')}</Badge>}{' '}{tr('agit avec votre identité : il ne lit que ce que vous pouvez lire, ne garde rien d’une question à l’autre côté serveur, et ne modifie rien sans votre validation.')}</p>
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
        {tr('Accessibilité : partiellement conforme au RGAA 4.1 (96 % des critères applicables).')}{' '}
        <a href={lang() === 'en' ? 'https://setlines.fr/en/accessibility.html' : 'https://setlines.fr/accessibilite.html'} target="_blank" rel="noreferrer" className="text-accent underline">
          {tr('Lire la déclaration d’accessibilité')}
          <NewTabHint />
        </a>
      </p>
      <ProductRoadmap />
      <SecurityJournal />
      {health.data && (
        <p className="m-0 text-[length:var(--sl-text-min)] text-muted">{tr('Setlines {version} · serveur {build} · interface {UI_BUILD}{v} — à indiquer dans un retour pour qu’il soit rattaché à la bonne version.', { version: health.data.version, build: health.data.build, UI_BUILD, v: UI_BUILT_AT && UI_BUILD !== 'dev' ? tr(' (construite le {slice})', { slice: UI_BUILT_AT.slice(0, 10) }) : '' })}{sameBuild(UI_BUILD, health.data.build) === false && tr(' L’interface ouverte ne correspond pas au serveur : rechargez la page.')}
        </p>
      )}
    </div>
  )
}

const ROADMAP_STATUS = { in_progress: [tr('En cours'), 'accent'], planned: [tr('Prévu'), 'neutral'], released: [tr('Livré'), 'calm'] } as const

/** Feuille de route du produit (lot CO) : ce qui arrive, ce qui est en cours, ce qui est livré. */
function ProductRoadmap() {
  const q = useQuery({ queryKey: ['product-roadmap'], queryFn: api.productRoadmap })
  const rows = q.data ?? []
  if (!rows.length) return null
  return (
    <Card className="flex flex-col">
      <h2 className="m-0 border-b border-line px-5 py-3 text-[length:var(--sl-text)] font-semibold">{tr('Feuille de route de Setlines')}</h2>
      <ul className="m-0 flex list-none flex-col p-0">
        {rows.map((r) => (
          <li key={r.id} className="flex flex-col gap-0.5 border-b border-line px-5 py-2.5 last:border-0">
            <span className="flex flex-wrap items-baseline gap-2">
              <Badge tone={ROADMAP_STATUS[r.status][1]}>{ROADMAP_STATUS[r.status][0]}</Badge>
              <span className="font-medium">{r.title}</span>
              {r.horizon && <span className="text-[length:var(--sl-text-small)] text-muted">{r.status === 'released' ? `version ${r.horizon}` : r.horizon}</span>}
            </span>
            {r.detail && <span className="text-[length:var(--sl-text-small)] text-muted">{r.detail}</span>}
          </li>
        ))}
      </ul>
      <p className="m-0 px-5 py-2.5 text-[length:var(--sl-text-small)] text-muted">{tr('Une idée, un besoin ? « Envoyer un retour » : chaque retour est lu et rattaché à cette feuille de route.')}</p>
    </Card>
  )
}

/** Sécurité et mises à jour (lot CK) : le journal publié par l'équipe Setlines, en clair. */
function SecurityJournal() {
  const q = useQuery({ queryKey: ['security-journal'], queryFn: api.platform.securityJournal })
  const rows = q.data ?? []
  if (!rows.length) return null
  const label = { securite: tr('Sécurité'), conformite: tr('Conformité'), 'mise-a-jour': tr('Mise à jour') } as const
  return (
    <Card className="flex flex-col">
      <h2 className="m-0 border-b border-line px-5 py-3 text-[length:var(--sl-text)] font-semibold">{tr('Sécurité et mises à jour')}</h2>
      <ul className="m-0 flex list-none flex-col p-0">
        {rows.slice(0, 12).map((n) => (
          <li key={n.id} className="flex flex-col gap-0.5 border-b border-line px-5 py-2.5 last:border-0">
            <span className="flex flex-wrap items-baseline gap-2">
              <Badge>{label[n.kind]}</Badge>
              <span className="font-medium">{n.title}</span>
              <span className="text-[length:var(--sl-text-small)] text-muted">
                {new Date(n.published_on).toLocaleDateString(locale())}
                {n.version ? tr(' · version {version}', { version: n.version }) : ''}
              </span>
            </span>
            <span className="text-[length:var(--sl-text-small)] text-muted">{n.detail}</span>
          </li>
        ))}
      </ul>
    </Card>
  )
}
