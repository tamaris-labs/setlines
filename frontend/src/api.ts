// Façade (A3.2) : types et appels vivent dans src/api/<domaine>.ts, mêmes domaines que le
// serveur ; ce module les réexporte et recompose `api`. Code neuf : importer du domaine.
export type { AgendaEvent, AgendaScope } from './lib/agenda'
export { ApiError, whenUnauthenticated, lastApiActivity, listenTrash, ReasonDeclined, isDeclined, onReasonNeeded, isStale, needsReason } from './api/client'
export * from './api/governance'
export * from './api/organisation'
export * from './api/projects'
export * from './api/core'
export * from './api/identity'
export * from './api/planning'
export * from './api/portfolio'
export * from './api/agile'
export * from './api/risks'
export * from './api/arbitrage'
export * from './api/collaboration'
export * from './api/requests'
export * from './api/resources'
export * from './api/ai'
export * from './api/platform'
export * from './api/budget'
export * from './api/compliance'
import { governanceApi } from './api/governance'
import { organisationApi } from './api/organisation'
import { projectsApi } from './api/projects'
import { coreApi } from './api/core'
import { identityApi } from './api/identity'
import { planningApi } from './api/planning'
import { portfolioApi } from './api/portfolio'
import { agileApi } from './api/agile'
import { risksApi } from './api/risks'
import { arbitrageApi } from './api/arbitrage'
import { collaborationApi } from './api/collaboration'
import { requestsApi } from './api/requests'
import { resourcesApi } from './api/resources'
import { aiApi } from './api/ai'
import { platformApi } from './api/platform'
import { budgetApi, fundingApi } from './api/budget'
import { complianceApi } from './api/compliance'

export const api = {
  ...governanceApi,
  ...organisationApi,
  ...projectsApi,
  ...coreApi,
  ...identityApi,
  ...planningApi,
  ...portfolioApi,
  ...agileApi,
  ...risksApi,
  ...arbitrageApi,
  ...collaborationApi,
  ...requestsApi,
  ...resourcesApi,
  ...aiApi,
  ...platformApi,
  ...budgetApi,
  ...fundingApi,
  ...complianceApi,
}
