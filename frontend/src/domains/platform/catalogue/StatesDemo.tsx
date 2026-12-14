import { useState } from 'react'
import { ApiError } from '../../../api/client'
import { Button } from '../../../components/ui/Button'
import { Card } from '../../../components/ui/Card'
import { EmptyState } from '../../../components/ui/EmptyState'
import { QueryState, type QueryLike } from '../../../components/ui/QueryState'
import { SavedMarkView, type SaveState } from '../../../components/ui/SavedMark'
import { Loading } from '../../../components/ui/Skeleton'
import { notifyError } from '../../../lib/apiError'
import { tr } from '../../../lib/i18n'

const failed = (error: unknown): QueryLike<string[]> => ({ isPending: false, isError: true, error, fetchStatus: 'idle', refetch: () => undefined })

/** États et messages (cahier 0.7, § 7 et 8) : squelette, vide, échecs, notification d'erreur qui reste. */
export function StatesDemo() {
  return (
    <div className="flex flex-col gap-6">
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="flex flex-col gap-2">
          <h3 className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Squelette : liste')}</h3>
          <Loading lines={3} />
        </div>
        <div className="flex flex-col gap-2">
          <h3 className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Squelette : tableau')}</h3>
          <Loading shape="table" lines={3} />
        </div>
        <div className="flex flex-col gap-2">
          <h3 className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Squelette : chiffres clés')}</h3>
          <Loading shape="metrics" />
        </div>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <EmptyState action={<Button variant="secondary">{tr('Créer un projet')}</Button>}>
          {tr('Aucun projet dans ce portefeuille. Créez le premier, ou importez une liste.')}
        </EmptyState>
        <Card className="flex flex-col gap-2">
          <h3 className="m-0">{tr('Risques ouverts')}</h3>
          <EmptyState size="block" action={<a href="#/design-system" className="sl-link">{tr('Effacer les filtres')}</a>}>
            {tr('Aucun risque ne correspond aux filtres.')}
          </EmptyState>
        </Card>
      </div>
      <div className="grid gap-6 lg:grid-cols-3">
        <QueryState query={failed(new ApiError(403, tr('Ce projet est confidentiel.')))} contact={tr('Demandez l’accès au responsable du projet.')} fallback="">
          {() => null}
        </QueryState>
        <QueryState query={failed(new ApiError(404, ''))} fallback="">
          {() => null}
        </QueryState>
        <QueryState query={failed(new ApiError(500, ''))} fallback={tr('Les demandes ne se sont pas chargées. Réessayez dans un instant.')}>
          {() => null}
        </QueryState>
      </div>
      <SaveDemo />
      <div>
        <Button variant="secondary" onClick={() => notifyError(new Error(tr('L’enregistrement a échoué : le serveur ne répond pas.')))}>
          {tr('Montrer une notification d’erreur')}
        </Button>
      </div>
    </div>
  )
}

/** Marque d'enregistrement (0.7.2) : un enregistrement d'une seconde, réussi puis refusé, tour à tour */
function SaveDemo() {
  const [state, setState] = useState<SaveState>({ status: 'idle' })
  const [ok, setOk] = useState(true)
  const play = () => {
    setState({ status: 'pending' })
    setOk(!ok)
    window.setTimeout(() => setState(ok ? { status: 'success', at: Date.now() } : { status: 'error', error: new Error(tr('Le serveur ne répond pas.')) }), 1000)
  }
  return (
    <div className="flex flex-col gap-2">
      <h3 className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Marque d’enregistrement')}</h3>
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="secondary" onClick={play}>{tr('Enregistrer')}</Button>
        <SavedMarkView state={state} />
      </div>
    </div>
  )
}
