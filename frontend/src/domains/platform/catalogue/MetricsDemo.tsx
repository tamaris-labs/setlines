import { Metric, Metrics } from '../../../components/ui/Metrics'
import { tr } from '../../../lib/i18n'

/** Chiffres clés (0.7.3) : le rendu du style (une ligne entre filets en Registre), ou les tuiles. */
export function MetricsDemo() {
  return (
    <div className="flex flex-col gap-4">
      <Metrics label={tr('Chiffres clés')}>
        <Metric label={tr('Projets en cours')} value="24" />
        <Metric label={tr('En grosse mer')} value="3" tone="rough" />
        <Metric label={tr('Fin projetée')} value="12/03/2027" />
      </Metrics>
      <Metrics label={tr('Chiffres clés en tuiles')} variant="tiles">
        <Metric label={tr('Projets en cours')} value="24" />
        <Metric label={tr('En grosse mer')} value="3" tone="rough" />
        <Metric label={tr('Fin projetée')} value="12/03/2027" />
      </Metrics>
    </div>
  )
}
