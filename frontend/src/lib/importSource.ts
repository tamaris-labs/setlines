import { tr } from './i18n'

/** Ce que l'aperçu dit de l'outil d'origine d'un export CSV reconnu à ses en-têtes (0.6.3). */
export function sourceNotice(source: string | null | undefined): string | null {
  switch (source) {
    case 'jira':
      return tr('Export Jira reconnu')
    case 'redmine':
      return tr('Export Redmine reconnu')
    case 'openproject':
      return tr('Export OpenProject reconnu')
    case 'linear':
      return tr('Export Linear reconnu')
    case 'github':
      return tr('Export GitHub Issues reconnu')
    default:
      return null
  }
}

/** Les comptes du rapport à blanc d'une reprise de backlog, en une phrase. */
export function backlogSummary(r: { imported: number; epics_created: number; epics_reused: number; assigned: number; assigned_as_text: number }): string {
  const parts = [r.imported === 1 ? tr('1 story à reprendre') : tr('{imported} stories à reprendre', { imported: r.imported })]
  if (r.epics_created) parts.push(tr('Epics créées : {epics_created}', { epics_created: r.epics_created }))
  if (r.epics_reused) parts.push(tr('Epics retrouvées : {epics_reused}', { epics_reused: r.epics_reused }))
  if (r.assigned) parts.push(tr('Assignés rapprochés d’un membre : {assigned}', { assigned: r.assigned }))
  if (r.assigned_as_text) parts.push(tr('Assignés gardés en texte : {assigned_as_text}', { assigned_as_text: r.assigned_as_text }))
  return parts.join(' · ')
}

/** Clé d'un rapport à blanc : il ne vaut que pour le fichier, la correspondance et la destination qui l'ont produit. */
export function dryKey(file: File | null, ...inputs: unknown[]): string {
  return JSON.stringify([file?.name, file?.size, file?.lastModified, ...inputs])
}
