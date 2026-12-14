import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type Me } from '../../api'
import { Logo } from '../../components/Logo'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'
import { switchSession } from '../../lib/session'

/**
 * « Dans quelle organisation entrer ? » (0.1.0) : après le lien de connexion, quand la personne
 * appartient à plusieurs organisations. Ne liste que les siennes (celles que le serveur renvoie) ;
 * aucune donnée d'une organisation n'est chargée avant le choix.
 */
export function OrganisationChoicePage({ me }: { me: Me }) {
  const qc = useQueryClient()
  const [pending, setPending] = useState<string | null>(null)

  const enter = async (id: string, name: string) => {
    setPending(id)
    try {
      const next = await api.auth.switchOrganisation(id)
      switchSession(qc, next)
      window.location.hash = '#/?accueil'
      toast.success(tr('Vous êtes dans {name}', { name }))
    } catch (e) {
      toast.error((e as Error).message)
      setPending(null)
    }
  }

  const signOut = async () => {
    await api.auth.logout().catch(() => undefined)
    switchSession(qc, null)
    window.location.hash = '#/'
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-6 px-4 py-10">
      <span className="flex items-center gap-2.5 text-brand">
        <Logo size={28} />
        <span className="text-[length:var(--sl-page-title)] font-semibold tracking-tight text-ink">{tr('setlines')}</span>
      </span>
      <Card className="flex flex-col gap-4 p-5">
        <div className="flex flex-col gap-1">
          <h1 className="m-0 text-[length:var(--sl-card-title)] font-display-style">{tr('Dans quelle organisation entrer ?')}</h1>
          <p className="m-0 text-muted">{tr('Bonjour {name}. Votre adresse donne accès à plusieurs organisations.', { name: me.user.name })}</p>
        </div>
        <ul className="m-0 flex list-none flex-col gap-2 p-0">
          {(me.organisations ?? []).map((o) => (
            <li key={o.id}>
              <Button variant="secondary" className="w-full justify-start" disabled={pending !== null} onClick={() => void enter(o.id, o.name)}>
                {o.name}
              </Button>
            </li>
          ))}
        </ul>
        <Button variant="ghost" className="self-start" onClick={() => void signOut()}>{tr('Se déconnecter')}</Button>
      </Card>
    </main>
  )
}
