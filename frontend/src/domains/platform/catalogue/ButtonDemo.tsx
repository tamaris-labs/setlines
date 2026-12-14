import { Button, IconButton } from '../../../components/ui/Button'
import { tr } from '../../../lib/i18n'

/** Boutons (cahier 0.7, § 3) : variantes, tailles, en cours, bloqué, bouton icône. Rassemblé au catalogue par le lot 6. */
export function ButtonDemo() {
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="primary">{tr('Créer le risque')}</Button>
        <Button>{tr('Exporter le registre')}</Button>
        <Button variant="ghost">{tr('Annuler')}</Button>
        <Button variant="danger">{tr('Supprimer définitivement')}</Button>
        <Button variant="link" size="word">{tr('+ Risque')}</Button>
        <Button variant="primary" size="sm">{tr('Créer la tâche')}</Button>
      </div>
      <div className="flex flex-wrap items-start gap-4">
        <Button variant="primary" busy>{tr('Enregistrer le risque')}</Button>
        <Button busy busyLabel={tr('Import en cours…')}>{tr('Importer le planning')}</Button>
        <Button variant="primary" blocked={tr('Le sprint est clos : rouvrez-le pour y ajouter une story.')}>{tr('Ajouter la story')}</Button>
        <Button reasonBeside blocked={tr('Réservé à la direction')}>{tr('Valider l’arbitrage…')}</Button>
        <IconButton label={tr('Supprimer le risque')} icon={<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"><path d="M4 4l8 8M12 4l-8 8" /></svg>} />
      </div>
    </div>
  )
}
