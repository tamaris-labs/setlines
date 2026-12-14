import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '../../api'
import { notifyError } from '../../lib/apiError'
import { tr } from '../../lib/i18n'
import { Badge } from '../../components/ui/Badge'
import { Card, CardHeader } from '../../components/ui/Card'
import { Checkbox } from '../../components/ui/Field'
import { QueryState } from '../../components/ui/QueryState'
import { toast } from '../../components/ui/toast'

/**
 * Dossier réseau au nom de chaque personne (administration, 1.0.8) : le partage Windows relié à un
 * projet s'ouvre dans le panneau Fichiers avec les droits Windows de la personne (délégation
 * Kerberos contrainte, réglée sur le serveur). Sans réglage du serveur, ou désactivé : le chemin
 * reste à copier, comme avant.
 */
export function NetworkFolderSettings() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['network-admin'], queryFn: api.network.admin })
  const save = useMutation({
    mutationFn: (enabled: boolean) => api.network.save(enabled),
    onSuccess: (s) => {
      qc.setQueryData(['network-admin'], s)
      qc.invalidateQueries({ queryKey: ['storage'] })
      toast.success(s.enabled ? tr('Dossier réseau activé') : tr('Dossier réseau désactivé'))
    },
    onError: (e: Error) => notifyError(e),
  })
  const s = query.data
  if (!s) return <QueryState query={query} shape="block" fallback={tr('Le réglage du partage réseau ne s’est pas chargé.')}>{() => null}</QueryState>
  const note = (text: string) => <p className="m-0 border-b border-line px-5 py-2.5 text-[length:var(--sl-text-small)] text-muted">{text}</p>
  return (
    <Card>
      <CardHeader
        title={tr('Partage réseau au nom de chaque personne')}
        subtitle={tr('Le partage Windows relié à un projet s’ouvre dans le panneau Fichiers, avec les droits Windows de chacun. Setlines n’a aucun compte qui lit les partages.')}
        actions={<Badge tone={s.enabled ? 'calm' : 'neutral'}>{s.enabled ? tr('Activé') : tr('Chemin à copier')}</Badge>}
      />
      {s.server_ready ? (
        <>
          {note(tr('Domaine {realm} · serveurs de fichiers : {servers} · nom du service : HTTP/{host}', { realm: s.realm ?? '', servers: s.servers.join(', '), host: s.service_host ?? '' }))}
          {note(tr('Chaque personne est reconnue par son nom Windows : renseigné dans Équipe et droits, repris de la connexion unique, ou son adresse si c’est son nom Windows. {n} membre(s) ont un nom Windows renseigné.', { n: s.named_members }))}
          {note(tr('Les navigateurs doivent compter Setlines parmi les sites de l’intranet (stratégie de groupe) ; une connexion par ADFS ou OpenID Connect ne suffit pas à ouvrir le partage.'))}
        </>
      ) : (
        note(tr('Le serveur n’est pas réglé pour le partage réseau : compte de service, délégation « Kerberos uniquement » et table de clés, décrits dans le guide d’installation. En attendant, chaque projet garde son chemin à copier.'))
      )}
      <div className="px-5 py-4">
        <Checkbox
          checked={s.enabled}
          disabled={!s.server_ready || save.isPending}
          onChange={(enabled) => save.mutate(enabled)}
          label={tr('Ouvrir le partage réseau des projets au nom de chaque personne')}
        />
      </div>
    </Card>
  )
}
