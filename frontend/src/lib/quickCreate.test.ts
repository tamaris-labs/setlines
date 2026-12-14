import { describe, expect, it } from 'vitest'

import type { Project } from '../api'
import { canCreateHere, fallbackPage } from './quickCreate'

describe('fallbackPage', () => {
  it('« Nouvelle tâche » ne tient pas lieu d’action principale sur les équipes', () => {
    expect(fallbackPage('teams')).toBe(false)
    expect(fallbackPage('team')).toBe(false)
  })

  it('les écrans de pilotage gardent le « + » de repli', () => {
    expect(fallbackPage('dashboard')).toBe(true)
  })
})

describe('canCreateHere', () => {
  const project = (id: string, can_edit: boolean, children: Project[] = []) =>
    ({ id, children, access: { can_edit } }) as unknown as Project
  const projects = [project('lu', false), project('programme', false, [project('modifiable', true)])]

  it('hors fiche : un projet modifiable suffit', () => {
    expect(canCreateHere(projects, null)).toBe(true)
  })

  it('sur une fiche en lecture : pas de « + Nouvelle tâche » (1.0.4)', () => {
    expect(canCreateHere(projects, 'lu')).toBe(false)
    expect(canCreateHere(projects, 'inconnu')).toBe(false)
  })

  it('sur une fiche modifiable, ou un programme qui en contient une : proposé', () => {
    expect(canCreateHere(projects, 'modifiable')).toBe(true)
    expect(canCreateHere(projects, 'programme')).toBe(true)
  })
})
