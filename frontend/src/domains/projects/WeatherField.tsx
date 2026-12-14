import { useEffect, useRef, useState } from 'react'

import { type Weather } from '../../api'
import { Input } from '../../components/ui/Field'
import { WeatherBadge, WeatherIcon, weatherLabel, weatherMeaning } from '../../components/WeatherIcon'
import { radioKeys } from '../../lib/radioArrows'
import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'
import { scrollBehavior } from '../../lib/motion'

/**
 * « Donner des nouvelles » (#303, USA-12) : le sélecteur de météo est replié ; le bouton le déplie et
 * place le curseur dans « Pourquoi ? ». La demande attend le champ s'il n'est pas encore affiché
 * (changement d'onglet).
 */
let newsPending = false
export const NEWS_EVENT = 'setline:give-news'
export function requestNews() {
  newsPending = true
  window.dispatchEvent(new Event(NEWS_EVENT))
}

const WEATHER_LINK = 'inline-flex min-h-[var(--sl-target-min)] items-center px-1 text-[length:var(--sl-text-min)] font-normal text-accent hover:underline'
export function WeatherField({ value, edit, onPick }: { value: Weather; edit: boolean; onPick: (w: Weather, comment?: string) => void }) {
  const [open, setOpen] = useState(false)
  const [focusComment, setFocusComment] = useState(false)
  useEffect(() => {
    const take = () => {
      if (!edit || !newsPending) return
      newsPending = false
      setOpen(true)
      setFocusComment(true)
    }
    take()
    window.addEventListener(NEWS_EVENT, take)
    return () => window.removeEventListener(NEWS_EVENT, take)
  }, [edit])
  if (edit && open)
    return (
      <span className="flex flex-col gap-1 text-[length:var(--sl-text)] font-normal">
        <WeatherPicker value={value} focusComment={focusComment} onPick={(w, c) => { onPick(w, c); setOpen(false); setFocusComment(false) }} />
        <button type="button" className="inline-flex min-h-[var(--sl-target-min)] w-fit items-center text-[length:var(--sl-text-min)] font-normal text-accent hover:underline" onClick={() => setOpen(false)}>{tr('Fermer')}</button>
      </span>
    )
  return (
    <span className="flex flex-wrap items-center gap-2">
      <WeatherBadge weather={value} />
      {edit && <button type="button" className={WEATHER_LINK} onClick={() => setOpen(true)} aria-label={tr('Modifier la météo du projet')}>{tr('Modifier')}</button>}
      {/* « Rien à signaler » (choix du 24/11) : la même météo, datée du jour, en un geste */}
      {edit && <button type="button" className={WEATHER_LINK} onClick={() => onPick(value)}>{tr('Rien à signaler')}</button>}
    </span>
  )
}

function WeatherPicker({ value, onPick, focusComment }: { value: Weather; onPick: (w: Weather, comment?: string) => void; focusComment?: boolean }) {
  const [comment, setComment] = useState('')
  const commentRef = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (!focusComment) return
    commentRef.current?.scrollIntoView({ block: 'center', behavior: scrollBehavior() })
    commentRef.current?.focus({ preventScroll: true })
  }, [focusComment])
  return (
    <div className="flex flex-col gap-2">
      {/* Flèches : le focus passe d'une météo à l'autre ; Espace ou Entrée choisit (0.3.1) */}
      <div role="radiogroup" aria-label={tr('Météo du projet')} className="flex gap-1" onKeyDown={radioKeys()}>
        {(['calm', 'swell', 'rough'] as Weather[]).map((w) => (
          <button
            key={w}
            type="button"
            role="radio"
            aria-checked={value === w}
            tabIndex={value === w ? 0 : -1}
            title={`${weatherLabel[w]} : ${weatherMeaning[w]}`}
            onClick={() => {
              onPick(w, comment || undefined)
              setComment('')
            }}
            className={cn(
              'flex flex-1 flex-col items-center gap-1 rounded-ui-sm border px-2 py-1.5 text-[length:var(--sl-text-min)] transition-colors',
              value === w ? 'border-current bg-sunken font-semibold' : 'border-transparent text-muted hover:bg-sunken',
            )}
            style={value === w ? { color: `var(--sl-${w})` } : undefined}
          >
            <WeatherIcon weather={w} size={16} />
            {weatherLabel[w]}
          </button>
        ))}
      </div>
      <Input
        ref={commentRef}
        aria-label={tr('Commentaire joint au prochain changement de météo')}
        placeholder={tr('Pourquoi ? (facultatif)')}
        value={comment}
        maxLength={1000}
        onChange={(e) => setComment(e.target.value)}
        className="h-[calc(var(--sl-control-h)-6px)] text-[length:var(--sl-text-small)]"
      />
    </div>
  )
}

