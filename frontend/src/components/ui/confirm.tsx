import { useEffect, useState } from 'react'

import { Button } from './Button'
import { Dialog, DialogClose, DialogContent } from './Dialog'
import { Field, Input } from './Field'
import { onReasonNeeded } from '../../api'
import { tr } from '../../lib/i18n'

type Ask = { title: string; text: string; action: string; trash: boolean; typed: string | null; reason?: boolean; field?: { label: string; placeholder: string }; safe?: boolean; resolve: (ok: boolean, reason?: string) => void }
let show: ((a: Ask) => void) | null = null

/**
 * Règle des suppressions (#180, contrôlée par `lib/deletions.test.ts`) : un objet qui va à la
 * corbeille se supprime en un geste, avec « Annuler » dans la notification ; une confirmation ne
 * s'y ajoute que s'il emporte d'autres éléments (`trash` : rappel de la corbeille). Une
 * suppression définitive demande toujours une confirmation qui nomme l'objet et ce qu'il entraîne.
 * Retirer un accès (membre, session, dépendance) demande une confirmation qui nomme la personne et
 * ce qu'elle perd, puis la notification propose « Annuler » quand c'est possible (B-39, rc.26).
 */
export function askConfirm(title: string, text: string, action = tr('Supprimer'), { trash = false, safe = false } = {}): Promise<boolean> {
  return new Promise((resolve) => (show ? show({ title, text, action, trash, typed: null, safe, resolve }) : resolve(true)))
}

/**
 * Garde d'une saisie (cahier 0.7, § 2.2) : « Garder » prend le focus, Entrée ne détruit jamais
 * une saisie (panel ergonome de la 0.7.1).
 */
export const askDiscard = () =>
  askConfirm(tr('Abandonner la saisie ?'), tr('Ce que vous avez saisi ne sera pas enregistré.'), tr('Abandonner la saisie'), { safe: true })

/** Forme attendue du nom à ressaisir : en minuscules, espaces de bord retirés. */
const typedForm = (name: string) => name.trim().toLocaleLowerCase('fr')

/**
 * Action lourde sur la cohérence d'un projet (B-39) : clore un projet, changer de chef de projet,
 * retirer son propre accès. Le bouton reste inactif tant que le nom (du projet, ou de
 * l'organisation) n'est pas ressaisi en minuscules.
 */
export function askTyped(title: string, text: string, name: string, action: string): Promise<boolean> {
  return new Promise((resolve) => (show ? show({ title, text, action, trash: false, typed: typedForm(name), resolve }) : resolve(true)))
}

/**
 * Changement d'un projet lancé (rc.27, option C) : un court motif, joint au journal avec l'écart à
 * la référence. Renvoie le motif, ou null si la personne renonce.
 */
export function askReason(title: string, text: string, action: string): Promise<string | null> {
  return new Promise((resolve) =>
    show ? show({ title, text, action, trash: false, typed: null, reason: true, resolve: (ok, why) => resolve(ok ? (why ?? '').trim() : null) }) : resolve(''),
  )
}

/**
 * Un court message avant une action qui prévient des personnes (actions groupées, 0.8.0 :
 * demander un point sur plusieurs projets). Renvoie le message, ou null si la personne renonce.
 */
export function askMessage(title: string, text: string, action: string, field: { label: string; placeholder: string }): Promise<string | null> {
  return new Promise((resolve) =>
    show ? show({ title, text, action, trash: false, typed: null, reason: true, field, resolve: (ok, why) => resolve(ok ? (why ?? '').trim() : null) }) : resolve(null),
  )
}

/** Le motif d'un écart à la référence, demandé quand le serveur le réclame (`lib/reason.ts`) */
export const askGap = () =>
  askReason(
    tr('Écart à la référence'),
    tr('Le projet est lancé : sa référence reste celle du lancement. Le motif figure au journal, avec l’écart.'),
    tr('Enregistrer'),
  )

export function ConfirmHost() {
  const [ask, setAsk] = useState<Ask | null>(null)
  const [typed, setTyped] = useState('')
  // Toute écriture qui déplace la référence d'un projet lancé demande son motif ici (api.ts)
  useEffect(() => {
    onReasonNeeded(askGap)
    return () => onReasonNeeded(null)
  }, [])
  useEffect(() => {
    show = (a) => {
      setTyped('')
      setAsk(a)
    }
    return () => {
      show = null
    }
  }, [])
  const close = (ok: boolean) => {
    ask?.resolve(ok, typed)
    setAsk(null)
  }
  const blocked = ask?.reason ? typed.trim().length < 3 : Boolean(ask?.typed) && typedForm(typed) !== ask?.typed
  return (
    <Dialog open={Boolean(ask)} onOpenChange={(o) => !o && close(false)}>
      {ask && (
        <DialogContent title={ask.title} description={ask.text}>
          <form
            className="flex flex-col gap-3"
            onSubmit={(e) => {
              e.preventDefault()
              if (!blocked) close(true)
            }}
          >
            {ask.trash && <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Vous pourrez l’annuler juste après, ou la retrouver 30 jours dans la corbeille du projet.')}</p>}
            {ask.reason && (
              <Field label={ask.field?.label ?? tr('Motif du changement')}>
                {(id) => <Input id={id} value={typed} autoFocus maxLength={300} placeholder={ask.field?.placeholder ?? tr('Par exemple : livraison du fournisseur décalée')} onChange={(e) => setTyped(e.target.value)} />}
              </Field>
            )}
            {ask.typed && (
              <Field label={tr('Tapez « {name} » pour confirmer', { name: ask.typed })}>
                {(id) => <Input id={id} value={typed} autoFocus autoComplete="off" spellCheck={false} onChange={(e) => setTyped(e.target.value)} />}
              </Field>
            )}
            <div className="mt-1 flex justify-end gap-2">
              <DialogClose asChild>
                <Button type="button" variant="ghost" autoFocus={ask.safe} data-autofocus={ask.safe || undefined}>{tr('Garder')}</Button>
              </DialogClose>
              <Button type="submit" autoFocus={!ask.typed && !ask.reason && !ask.safe} data-autofocus={(!ask.typed && !ask.reason && !ask.safe) || undefined} variant={ask.reason ? 'primary' : 'danger'} disabled={blocked && !ask.reason} blocked={ask.reason && blocked ? tr('Écrivez au moins trois caractères') : undefined}>
                {ask.action}
              </Button>
            </div>
          </form>
        </DialogContent>
      )}
    </Dialog>
  )
}
