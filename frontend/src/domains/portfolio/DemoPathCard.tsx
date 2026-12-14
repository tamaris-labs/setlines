import { useState } from 'react'

import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { demoPath, FULL_STEP, setDemoPath, shownSteps } from '../../lib/demoPaths'
import { tr } from '../../lib/i18n'
import { demoPreset, setDemoPreset, useHidden } from '../../lib/modules'
import { useMe } from '../../lib/session'

/**
 * Parcours de dix minutes (1.1.1) : choisi à l'entrée de la démonstration, il se suit depuis le
 * tableau de bord. La petite équipe finit par le passage au mode complet, sur les mêmes données.
 */
export function DemoPathCard() {
  const me = useMe().data
  const hidden = useHidden(me)
  const [path, setPath] = useState(demoPath)
  if (!me?.demo_organisation || !path) return null
  const small = demoPreset() === 'petite'
  const steps = shownSteps(path, hidden).filter((s) => s !== FULL_STEP)
  const end = () => {
    setDemoPath(null)
    setPath(null)
  }
  return (
    <Card className="lg:col-span-2">
      <CardHeader
        title={tr('Parcours de dix minutes')}
        subtitle={small ? tr('Petite équipe : le menu réduit à l’essentiel.') : undefined}
        actions={<Button size="sm" variant="ghost" onClick={end}>{tr('Terminer le parcours')}</Button>}
      />
      <ol className="m-0 flex flex-col gap-1.5 px-5 pb-4 pl-10">
        {steps.map((s) => (
          <li key={s.label}>
            <a href={s.link}>{s.label}</a>
            <span className="text-muted">{` : ${s.detail}`}</span>
          </li>
        ))}
      </ol>
      {path.mode === 'petite' && (
        <div className="flex flex-wrap items-center gap-3 border-t border-line px-5 py-3">
          <span className="text-muted">{small ? FULL_STEP.detail : tr('Mode complet : les mêmes données, toutes les fonctions.')}</span>
          {small ? (
            <Button
              size="sm"
              onClick={() => setDemoPreset('portefeuille')}
            >
              {FULL_STEP.label}
            </Button>
          ) : (
            <Button size="sm" variant="ghost" onClick={() => setDemoPreset('petite')}>
              {tr('Revenir à la petite équipe')}
            </Button>
          )}
        </div>
      )}
    </Card>
  )
}
