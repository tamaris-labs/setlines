import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type InactiveSettings } from '../../api'
import { useMe } from '../../lib/session'
import { Button, linkButton } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { Input } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

/** Comptes externes inactifs (0.1.2, #164) : désactivé par défaut ; deux délais réglables. */
function InactiveCard() {
  const qc = useQueryClient()
  const demo = Boolean(useMe().data?.demo_organisation)
  const query = useQuery({ queryKey: ['privacy-inactive'], queryFn: api.privacy.inactive })
  const [draft, setDraft] = useState<InactiveSettings | null>(null)
  const save = useMutation({
    mutationFn: api.privacy.setInactive,
    onSuccess: (s) => {
      qc.setQueryData(['privacy-inactive'], s)
      setDraft(null)
      toast.success(tr('Réglage enregistré'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const current = draft ?? query.data
  if (!current) return null
  const set = (patch: Partial<InactiveSettings>) => setDraft({ ...current, ...patch })
  return (
    <Card>
      <CardHeader
        title={tr('Comptes externes inactifs')}
        subtitle={tr('Invités et prestataires sans connexion : un courriel les prévient de la date d’effacement ; sans connexion d’ici là, leurs données sont effacées comme par « Effacer ». Désactivé par défaut.')}
      />
      <div className="flex flex-col gap-3 px-5 pb-5">
        {demo && <p className="m-0 text-muted">{tr('Démonstration : les comptes y sont remis à zéro chaque nuit.')}</p>}
        <label className="flex items-center gap-2">
          <input type="checkbox" className="shrink-0" checked={current.enabled} disabled={demo} onChange={(e) => set({ enabled: e.target.checked })} />
          {tr('Effacer les comptes externes inactifs')}
        </label>
        <div className="flex flex-wrap items-center gap-2">
          <span>{tr('Prévenir après')}</span>
          <Input type="number" min={30} max={1095} className="w-24" aria-label={tr('Jours sans connexion avant l’avertissement')} value={current.warn_days} disabled={demo} onChange={(e) => set({ warn_days: Number(e.target.value) })} />
          <span>{tr('jours sans connexion, effacer')}</span>
          <Input type="number" min={7} max={365} className="w-24" aria-label={tr('Jours entre l’avertissement et l’effacement')} value={current.erase_days} disabled={demo} onChange={(e) => set({ erase_days: Number(e.target.value) })} />
          <span>{tr('jours après l’avertissement.')}</span>
        </div>
        {draft && (
          <div>
            <Button size="sm" disabled={save.isPending} onClick={() => save.mutate(draft)}>{tr('Enregistrer')}</Button>
          </div>
        )}
      </div>
    </Card>
  )
}

/**
 * Réglages, onglet Données et RGPD : export complet (réversibilité) et durées de
 * conservation appliquées par Setlines, à reporter dans le registre des traitements.
 */
export function PrivacyPanel() {
  const [recordings, setRecordings] = useState(false)
  const register = useQuery({ queryKey: ['privacy-register'], queryFn: api.privacy.register })
  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardHeader
          title={tr('Export complet de l’organisation')}
          subtitle={tr('Toutes vos données dans une archive ZIP : données en JSON, classeur Excel lisible, documents déposés. Format ouvert, réutilisable sans Setlines.')}
        />
        <div className="flex flex-wrap items-center gap-4 px-5 pb-5">
          <a className={linkButton('primary')} href={api.privacy.exportUrl(recordings)} download>{tr('Télécharger l’export')}</a>
          <label className="flex items-center gap-2 text-[length:var(--sl-text-small)]">
            <input type="checkbox" checked={recordings} onChange={(e) => setRecordings(e.target.checked)} />{tr('Inclure les enregistrements audio des séances encore conservés')}</label>
        </div>
      </Card>
      <Card>
        <CardHeader title={tr('Données des personnes')} subtitle={tr('Droit d’accès et droit à l’effacement : depuis Équipe et droits, sur la ligne de la personne. Chacun télécharge aussi ses propres données depuis le menu de son compte (Mes données).')} />
      </Card>
      <InactiveCard />
      <Card>
        <CardHeader title={tr('Durées de conservation')} subtitle={tr('Appliquées par Setlines. À reporter dans votre registre des traitements (modèle dans la documentation : docs/rgpd.md).')} />
        <div role="region" tabIndex={0} aria-label={tr('Durées de conservation, défilant')} className="overflow-x-auto">
          <table className="sl-table w-full min-w-[640px] border-collapse">
            <caption className="sr-only">{tr('Durées de conservation')}</caption>
            <thead>
              <tr className="text-left text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase">
                <th className="border-t border-line px-5 py-2.5 font-normal">{tr('Données')}</th>
                <th className="border-t border-line px-3 py-2.5 font-normal">{tr('Conservation')}</th>
                <th className="border-t border-line px-5 py-2.5 font-normal">{tr('Fondement')}</th>
              </tr>
            </thead>
            <tbody>
              {register.data?.map((r) => (
                <tr key={r.data}>
                  <td className="border-t border-line px-5 py-2.5 font-medium">{tr(r.data)}</td>
                  <td className="border-t border-line px-3 py-2.5">{tr(r.duration)}</td>
                  <td className="border-t border-line px-5 py-2.5 text-muted">{tr(r.basis)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  )
}
