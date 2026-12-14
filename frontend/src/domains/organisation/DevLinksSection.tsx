import { useQuery } from '@tanstack/react-query'
import { Suspense } from 'react'

import { api } from '../../api'
import { ProNote } from '../../components/ui/ProMark'
import { pro } from '../../lib/extensions'
import { tr } from '../../lib/i18n'
import { gestionOn, useHidden } from '../../lib/modules'
import { useMe } from '../../lib/session'

/**
 * Dépôt de code et Jira dans Réglages › Fonctions (#560) : une fonction qu'on active, cherchée
 * ici, plus dans « Discussions, canaux et courriel ». Masquée sans gestion de projets. Sans
 * licence qui ouvre le lien, ni panneau ni appel aux routes absentes (vérification de la 1.0.8) :
 * un mot dit que la fonction est Pro (1.1.1, propriétaire, 13/12).
 */
export function DevLinksSection() {
  const hidden = useHidden(useMe().data)
  const modules = useQuery({ queryKey: ['modules'], queryFn: api.modules.get })
  // Échec de lecture : l'écran Fonctions le dit déjà au-dessus (même requête, ModulesPanel) ;
  // la section reste absente plutôt que de s'afficher sans savoir si la licence l'ouvre
  if (modules.isError) return null
  if (!modules.data || !gestionOn(hidden)) return null
  const licensed = !modules.data.unlicensed.includes('code_link') && Boolean(pro.CodeLinkPanel || pro.JiraPanel)
  return (
    <section aria-labelledby="reglage-dev" className="flex flex-col gap-3">
      <h2 id="reglage-dev" className="m-0 text-[length:var(--sl-panel-title)] font-semibold">{tr('Dépôt de code et Jira')}</h2>
      {/* Sans licence, un mot plutôt qu'une section absente (1.1.1, propriétaire, 13/12) */}
      {!licensed && <ProNote what={tr('Le lien avec le dépôt de code et Jira')} />}
      {licensed && pro.CodeLinkPanel && <Suspense fallback={null}><pro.CodeLinkPanel /></Suspense>}
      {licensed && pro.JiraPanel && <Suspense fallback={null}><pro.JiraPanel /></Suspense>}
    </section>
  )
}
