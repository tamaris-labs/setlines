import { useQuery } from '@tanstack/react-query'

import { api } from '../../api'
import { Card, CardHeader } from '../../components/ui/Card'
import { tr } from '../../lib/i18n'
import { pro } from '../../lib/extensions'
import { NewTabHint } from '../../components/ui/NewTabHint'

/**
 * Carte « Version Pro » (0.6.0, maquettes 1 et 2), la dernière de Réglages › Fonctions,
 * administration seule (la route répond « introuvable » aux autres : rien ne s'affiche).
 * Image du socle : la liste des fonctions, sans prix ni bouton, et un lien texte. Image Pro :
 * le dépôt de la licence (`src/pro/LicencePanel.tsx`) prend la place de la liste.
 */
export function ProCard() {
  const q = useQuery({ queryKey: ['pro-list'], queryFn: api.modules.proList, retry: false })
  const list = q.data
  if (!list) return null
  const Licence = list.pro_present ? pro.LicencePanel : undefined
  if (Licence) return <Licence functions={list.functions} />
  return (
    <Card>
      <CardHeader
        title={tr('Version Pro')}
        subtitle={tr('Fonctions disponibles avec une licence Pro, désactivées jusqu’à ce que vous les activiez. Sans elles, rien ne change ici et aucune donnée n’en dépend.')}
      />
      <ProFunctions functions={list.functions} />
      <p className="m-0 border-t border-line px-5 py-3 text-[length:var(--sl-text-small)] text-muted">
        {tr('Renseignements :')}{' '}
        <a className="text-accent underline" href={`https://${list.info}`} target="_blank" rel="noreferrer">{list.info}<NewTabHint /></a>
      </p>
    </Card>
  )
}

/** Liste des fonctions Pro : ce que chacune apporte, et ce qu'on a aujourd'hui sans elle */
function ProFunctions({ functions }: { functions: { key: string; label: string; detail: string; now: string }[] }) {
  return (
    <ul className="m-0 flex list-none flex-col p-0">
      {functions.map((f) => (
        <li key={f.key} className="border-t border-line px-5 py-2.5">
          <span className="font-semibold">{f.label}</span>
          <span className="block text-[length:var(--sl-text-small)] text-muted">
            {f.detail}
            {f.now && <> {f.now}</>}
          </span>
        </li>
      ))}
    </ul>
  )
}
