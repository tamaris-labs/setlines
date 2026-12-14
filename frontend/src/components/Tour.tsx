import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'

import { api } from '../api'
import { tourSteps } from '../lib/assistant'
import { useMe } from '../lib/session'
import { aiStatusQuery } from './AssistantPanel'
import { Button } from './ui/Button'
import { fullLabel, navFor } from '../lib/nav'
import { hiddenFor } from '../lib/modules'
import { tr } from '../lib/i18n'
import { MOBILE_QUERY, matches } from '../lib/breakpoint'

export const onboardingQuery = { queryKey: ['onboarding'], queryFn: api.onboarding.get }

export function startTour() {
  window.dispatchEvent(new Event('setline:tour'))
}

/** Visite guidée (sans IA) : proposée une fois, relançable depuis l'Aide. */
export function Tour() {
  const me = useMe().data
  const qc = useQueryClient()
  const onboarding = useQuery({ ...onboardingQuery, enabled: Boolean(me) })
  const ai = useQuery({ ...aiStatusQuery, enabled: Boolean(me) })
  const [step, setStep] = useState<number | null>(null)
  const [box, setBox] = useState<DOMRect | null>(null)
  const seen = useMutation({
    mutationFn: () => api.onboarding.update({ tour_seen: true }),
    onSuccess: (o) => qc.setQueryData(['onboarding'], o),
  })

  const steps = me
    ? tourSteps({ isMember: me.is_member, isAdmin: me.is_admin, canArbitrate: Boolean(me.can_arbitrate), ai: Boolean(ai.data?.enabled), menu: tourMenu(me) })
    : []

  // Première venue sur un grand écran : la visite se propose d'elle-même
  const o = onboarding.data
  const proposed = useRef(false)
  useEffect(() => {
    if (proposed.current || !o) return
    proposed.current = true
    if (!o.tour_seen && !o.dismissed && !matches(MOBILE_QUERY)) setStep(0)
  }, [o])

  useEffect(() => {
    const onStart = () => setStep(0)
    window.addEventListener('setline:tour', onStart)
    return () => window.removeEventListener('setline:tour', onStart)
  }, [])

  const current = step === null ? null : steps[step]
  const target = current?.target
  useLayoutEffect(() => {
    if (!target) {
      setBox(null)
      return
    }
    const el = document.querySelector<HTMLElement>(`[data-tour="${target}"]`)
    if (!el || !el.offsetParent) {
      setBox(null)
      return
    }
    el.classList.add('sl-tour-target')
    el.scrollIntoView({ block: 'nearest' })
    setBox(el.getBoundingClientRect())
    return () => el.classList.remove('sl-tour-target')
  }, [target, step])

  // Clavier (RGAA 7.3, 12.8, audit 0.1.5 RGAA-05, 0.9.1) : la bulle prend le focus à chaque étape,
  // Échap la ferme, et le focus revient où il était avant la visite
  const bubble = useRef<HTMLDivElement>(null)
  const back = useRef<HTMLElement | null>(null)
  const open = step !== null && Boolean(current)
  useEffect(() => {
    if (!open) return
    if (!back.current) back.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
    bubble.current?.focus()
  }, [open, step])
  const end = () => {
    setStep(null)
    if (!onboarding.data?.tour_seen) seen.mutate()
    const to = back.current
    back.current = null
    if (to?.isConnected) to.focus()
  }
  const endRef = useRef(end)
  endRef.current = end
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      // Échap d'une autre fenêtre (palette, saisie) la ferme seule, sans finir la visite
      const other = document.activeElement?.closest('[role=dialog],[role=alertdialog]')
      if (e.key === 'Escape' && !e.defaultPrevented && (!other || other === bubble.current)) endRef.current()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open])

  if (!current || step === null) return null
  const last = step === steps.length - 1

  // La bulle se place à droite de l'élément (navigation) ou au-dessus (bouton en bas)
  const style: React.CSSProperties = box
    ? box.left > window.innerWidth / 2
      ? { top: Math.max(16, box.top - 190), left: Math.max(16, box.right - 340) }
      : { top: Math.min(window.innerHeight - 200, Math.max(16, box.top - 8)), left: box.right + 16 }
    : { top: '30vh', left: '50%', transform: 'translateX(-50%)' }

  return (
    <>
      {!box && <div className="sl-overlay fixed inset-0 z-[45] bg-overlay" onClick={end} />}
      <div
        ref={bubble}
        tabIndex={-1}
        role="dialog"
        aria-modal="false"
        aria-label={tr('Visite guidée : {title}', { title: current.title })}
        className="sl-pop fixed z-50 flex w-[min(340px,calc(100vw-32px))] flex-col gap-3 rounded-ui border border-line bg-surface p-4 text-ink shadow-pop"
        style={style}
      >
        <div className="flex items-baseline justify-between gap-2">
          <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{current.title}</h2>
          <span className="text-[length:var(--sl-text-min)] text-muted">
            {step + 1} / {steps.length}
          </span>
        </div>
        <p className="m-0 text-muted">{current.body}</p>
        <div className="flex items-center justify-between gap-2">
          <Button size="sm" variant="ghost" onClick={end}>
            {last ? tr('Fermer') : tr('Passer la visite')}
          </Button>
          <div className="flex gap-2">
            {step > 0 && (
              <Button size="sm" variant="secondary" onClick={() => setStep(step - 1)}>{tr('Précédent')}</Button>
            )}
            <Button size="sm" variant="primary" onClick={() => (last ? end() : setStep(step + 1))}>
              {last ? tr('C’est parti') : tr('Suivant')}
            </Button>
          </div>
        </div>
      </div>
    </>
  )
}

function tourMenu(me: Parameters<typeof navFor>[0] & { demo_organisation?: boolean; hidden_modules?: string[] }) {
  const nav = navFor(me, hiddenFor(me))
  return [...nav.main, ...nav.explore, ...nav.admin].map((i) => ({ id: i.id, title: fullLabel(i) }))
}

