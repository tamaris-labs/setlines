import { useEffect, useState } from 'react'

import { api, type ProjectCompliance } from '../api'
import { tr } from '../lib/i18n'
import { Button } from './ui/Button'
import { Dialog, DialogClose, DialogContent } from './ui/Dialog'

type Ask = { projectId: string; name: string; compliance: boolean; resolve: (ok: boolean) => void }
let show: ((a: Ask) => void) | null = null

/**
 * « Lancer le projet » (rc.27, option B) avec sa porte de conformité (0.5.3, vues 5 et 6) : en mode
 * avertir, les points obligatoires manquants sont listés et le lancement se fait quand même ; en
 * mode bloquer, le lancement est impossible tant qu'un point n'est ni fait ni sans objet. Le
 * serveur refuse de toute façon (même porte pour l'assistant et l'API).
 */
export function askLaunch(projectId: string, name: string, compliance = true): Promise<boolean> {
  return new Promise((resolve) => (show ? show({ projectId, name, compliance, resolve }) : resolve(true)))
}

export const COMPLIANCE_ANCHOR = 'conformite'
/** Le bloc Conformité de la synthèse est replié (#496) : la fenêtre lui demande de s'ouvrir avant d'y aller. */
export const COMPLIANCE_OPEN_EVENT = 'setline-compliance-open'

export function LaunchHost() {
  const [ask, setAsk] = useState<Ask | null>(null)
  const [state, setState] = useState<ProjectCompliance | null | 'loading'>(null)
  useEffect(() => {
    show = (a) => {
      setAsk(a)
      // Module coupé ou conformité non lisible (1.0.6) : une simple confirmation, sans appel
      if (!a.compliance) return setState(null)
      setState('loading')
      api.compliance
        .project(a.projectId)
        .then(setState)
        .catch(() => setState(null))
    }
    return () => {
      show = null
    }
  }, [])
  const close = (ok: boolean) => {
    ask?.resolve(ok)
    setAsk(null)
  }
  const see = () => {
    close(false)
    // Le bloc est replié par défaut (#496) : on l'ouvre avant d'y aller
    window.dispatchEvent(new Event(COMPLIANCE_OPEN_EVENT))
    window.setTimeout(() => document.getElementById(COMPLIANCE_ANCHOR)?.scrollIntoView({ block: 'start' }), 0)
  }
  const ready = state !== 'loading'
  const launchGate = ready && state?.enabled ? state.checklists.filter((c) => c.gate === 'launch') : []
  const missing = launchGate.flatMap((c) => c.points.filter((p) => p.required && p.state === 'todo').map((p) => ({ list: c.name, label: p.label, block: c.mode === 'block' })))
  const blocking = missing.filter((m) => m.block)
  const shown = blocking.length ? blocking : missing
  return (
    <Dialog open={Boolean(ask)} onOpenChange={(o) => !o && close(false)}>
      {ask && (
        <DialogContent
          title={tr('Lancer « {name} »', { name: ask.name })}
          description={tr('Le projet entre dans le portefeuille, ses totaux et ses indicateurs. Son début, sa fin, son budget prévu et ses jalons deviennent sa référence : les écarts se mesureront par rapport à elle.')}
        >
          <div className="flex flex-col gap-3">
            {!ready && <p className="m-0 text-muted">{tr('Chargement…')}</p>}
            {shown.length > 0 && (
              <div role={blocking.length ? 'alert' : 'status'} className={blocking.length ? 'rounded-ui-sm border-l-4 border-danger bg-danger-soft px-3 py-2' : 'rounded-ui-sm border-l-4 border-line-strong bg-sunken px-3 py-2'}>
                {blocking.length ? (
                  <>
                    <strong className="block font-semibold text-danger"><span aria-hidden="true">■ </span>{blocking.length === 1 ? tr('Bloqué : lancement impossible tant que ce point n’est pas traité') : tr('Bloqué : lancement impossible tant que ces {n} points ne sont pas traités', { n: blocking.length })}</strong>
                    <span className="text-[length:var(--sl-text-small)]">{tr('La check-list est réglée pour bloquer par l’administration.')}</span>
                  </>
                ) : (
                  <>
                    <strong className="block font-semibold"><span aria-hidden="true">▲ </span>{missing.length === 1 ? tr('Attention : 1 point de conformité obligatoire reste à faire') : tr('Attention : {n} points de conformité obligatoires restent à faire', { n: missing.length })}</strong>
                    <span className="text-[length:var(--sl-text-small)]">{tr('Le projet peut être lancé ; le journal le gardera et le Panorama le signalera.')}</span>
                  </>
                )}
              </div>
            )}
            {shown.length > 0 && (
              <ul className="m-0 flex flex-col gap-1 pl-5">
                {shown.map((m, i) => (
                  <li key={i}>{m.list} : {m.label}</li>
                ))}
              </ul>
            )}
            {blocking.length > 0 && <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Faites le point, ou marquez-le « sans objet » avec son motif.')}</p>}
            <div className="mt-1 flex flex-wrap justify-end gap-2 max-sm:flex-col max-sm:items-stretch">
              {blocking.length ? (
                <>
                  <DialogClose asChild>
                    <Button type="button" variant="ghost">{tr('Fermer')}</Button>
                  </DialogClose>
                  <Button type="button" variant="primary" autoFocus onClick={see}>{tr('Voir la conformité du projet')}</Button>
                </>
              ) : (
                <>
                  {missing.length > 0 && <Button type="button" variant="ghost" className="mr-auto max-sm:mr-0" onClick={see}>{tr('Voir la conformité du projet')}</Button>}
                  <DialogClose asChild>
                    <Button type="button" variant="ghost">{tr('Annuler')}</Button>
                  </DialogClose>
                  <Button type="button" variant="primary" autoFocus disabled={!ready} onClick={() => close(true)}>{missing.length ? tr('Lancer quand même') : tr('Lancer le projet')}</Button>
                </>
              )}
            </div>
          </div>
        </DialogContent>
      )}
    </Dialog>
  )
}
