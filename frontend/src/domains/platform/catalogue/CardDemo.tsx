import { Card, CardHeader } from '../../../components/ui/Card'
import { tr } from '../../../lib/i18n'

/** Cartes (0.7.3, variantes fermées) : avec cadre ou sans, marge commune. */
export function CardDemo() {
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card pad="md">
        <CardHeader title={tr('Carte avec cadre')} />
        <p className="m-0 text-muted">{tr('Le cadre au rayon commun, la marge commune.')}</p>
      </Card>
      <Card variant="plain" pad="md">
        <CardHeader title={tr('Carte sans cadre')} />
        <p className="m-0 text-muted">{tr('Ni cadre ni fond, comme le style Registre partout.')}</p>
      </Card>
    </div>
  )
}
