import { useMutation } from '@tanstack/react-query'

import { api } from '../api'
import { useMe } from '../lib/session'
import { Button } from './ui/Button'
import { toast } from './ui/toast'
import { tr } from '../lib/i18n'

/**
 * « Discuter » (lot DK) : n'apparaît que si l'organisation délègue ses discussions à un outil
 * (Teams, Slack, Mattermost…). Le lien se demande au serveur au moment du clic : il ne contient
 * que le titre de l'élément, son lien Setlines et les adresses des personnes qui peuvent le
 * lire ; il s'ouvre dans un nouvel onglet. Les fils d'échanges internes restent disponibles.
 */
export function DiscussButton({
  kind,
  id,
  label = tr('Discuter'),
  size = 'sm',
  className,
}: {
  kind: 'task' | 'project' | 'person'
  id: string
  label?: string
  size?: 'sm' | 'md'
  className?: string
}) {
  const me = useMe().data
  const open = useMutation({
    // L'onglet s'ouvre tout de suite (sinon le navigateur le bloque), puis reçoit l'adresse
    mutationFn: async (tab: Window | null) => ({ tab, link: await api.discuss(kind, id) }),
    onSuccess: ({ tab, link }) => {
      if (!link.url) {
        tab?.close()
        toast(tr('Personne d’autre à joindre pour cet élément'))
        return
      }
      if (tab) tab.location.href = link.url
      else window.open(link.url, '_blank', 'noopener')
    },
    onError: (e: Error, tab) => {
      tab?.close()
      toast.error(e.message)
    },
  })
  if (!me || me.discussion_mode !== 'delegated' || !me.discussion_tool) return null
  if (kind === 'person' && !me.is_member) return null
  const tool = me.discussion_tool === 'teams' ? 'Teams' : me.discussion_tool === 'slack' ? 'Slack' : me.discussion_tool === 'mattermost' ? 'Mattermost' : tr('l’outil de discussion')
  return (
    <Button
      size={size}
      variant="secondary"
      className={className}
      title={tr('Ouvrir une discussion dans {tool} (nouvel onglet) : seuls le titre et le lien partent', { tool })}
      disabled={open.isPending}
      onClick={() => {
        const tab = window.open('', '_blank')
        if (tab) tab.opener = null
        open.mutate(tab)
      }}
    >
      {label}
    </Button>
  )
}
