/**
 * Résumé de la Qualité des données (rejeu du 18/11) : des projets, rangés une seule fois chacun
 * (à corriger s'il a au moins une erreur, sinon à vérifier, sinon sans remarque). Les trois
 * nombres font le total, au lieu de « 37 projets » pour 4 + 7 + 27 remarques. Module pur.
 */
export interface QualityProject {
  findings: { level: string }[]
}

export function qualityCounts(projects: QualityProject[]) {
  const toFix = projects.filter((p) => p.findings.some((f) => f.level === 'error')).length
  const clean = projects.filter((p) => p.findings.length === 0).length
  return { total: projects.length, toFix, toCheck: projects.length - toFix - clean, clean }
}
