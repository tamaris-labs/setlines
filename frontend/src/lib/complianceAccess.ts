import { api } from '../api'

/**
 * Conformité (0.5.3) lue d'un projet : membre seulement, hors vue prestataire et projet masqué
 * (« Projet confidentiel »), et module ouvert. Sinon le serveur répond « introuvable » (voulu) et la
 * console se couvrirait de 404. Hors des blocs de conformité, pour que leur code ne se charge que
 * si le module est ouvert (1.0.6).
 */
export const canReadCompliance = (p: { masked: boolean; access: { vendor_view: boolean } }, moduleHidden: boolean, member: boolean) =>
  member && !moduleHidden && !p.masked && !p.access.vendor_view

export const portfolioComplianceQuery = { queryKey: ['compliance', 'portfolio'], queryFn: api.compliance.portfolio }
