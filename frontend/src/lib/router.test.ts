import { describe, expect, it } from 'vitest'

import { boardPath, currentProjectId, hashParam, isWide, parentOf, parse, planPath, projectPath, routesFor, screenOf, scrollTarget, trashPath, withStory } from './router'

describe('parse', () => {
  it('reconnaît les pages de navigation', () => {
    expect(parse('')).toEqual({ page: 'portfolio' })
    expect(parse('#/')).toEqual({ page: 'portfolio' })
    expect(parse('#/planning')).toEqual({ page: 'planning' })
    expect(parse('#/partage/abcdefghijklmnopqrstuvwxyz_-0123')).toEqual({ page: 'share', id: 'abcdefghijklmnopqrstuvwxyz_-0123' })
    expect(parse('#/partage/court')).toEqual({ page: 'portfolio' })
    expect(parse('#/retours')).toEqual({ page: 'feedback' })
    expect(parse('#/equipage')).toEqual({ page: 'crew' })
    expect(parse('#/nouveau')).toEqual({ page: 'new' })
    expect(parse('#/peak')).toEqual({ page: 'peak' })
    expect(parse('#/carte?l=theme&p=a,b')).toEqual({ page: 'map' })
    expect(parse('#/tableau-de-bord')).toEqual({ page: 'dashboard' })
    expect(parse('#/demandes')).toEqual({ page: 'lineup' })
    expect(parse('#/demandes/0f8fad5b-d9cb-469f-a165-70867728950e')).toEqual({ page: 'request', id: '0f8fad5b-d9cb-469f-a165-70867728950e' })
    expect(parse('#/import?projet=abc')).toEqual({ page: 'import' })
    expect(parse('#/connexion?lien=expire')).toEqual({ page: 'portfolio' })
  })

  it('reconnaît une fiche projet', () => {
    const id = '0f8fad5b-d9cb-469f-a165-70867728950e'
    expect(parse(projectPath(id))).toEqual({ page: 'project', id })
    expect(parse(planPath(id))).toEqual({ page: 'project-plan', id })
    expect(parse(boardPath(id))).toEqual({ page: 'project-board', id })
    expect(parse(`#/projets/${id}/agile`)).toEqual({ page: 'project-agile', id })
    expect(parse(`${projectPath(id)}?onglet=instances`)).toEqual({ page: 'project', id })
    expect(parse(`#/seances/${id}`)).toEqual({ page: 'meeting', id })
    // Adresse d'un comité à suivre au téléphone (0.5.2)
    expect(parse(`#/comites/${id}?presentation=1`)).toEqual({ page: 'committees', id })
    expect(parse('#/notifications')).toEqual({ page: 'notifications' })
  })

  it('renvoie au portefeuille pour une adresse inconnue', () => {
    expect(parse('#/projets/pas-un-id')).toEqual({ page: 'portfolio' })
    expect(parse('#/nimporte')).toEqual({ page: 'portfolio' })
  })
})

describe('corbeille du projet (lot DD)', () => {
  const id = '0f8fad5b-d9cb-469f-a165-70867728950e'
  it('ouvre la Gouvernance du projet et désigne la corbeille', () => {
    expect(parse(trashPath(id))).toEqual({ page: 'project', id })
    expect(hashParam('onglet', trashPath(id))).toBe('parametres')
    expect(hashParam('section', trashPath(id))).toBe('corbeille')
  })
  it('reconnaît le projet de la page affichée, pour la palette de commandes', () => {
    expect(currentProjectId(planPath(id))).toBe(id)
    expect(currentProjectId(`#/projets/${id}/agile?vue=backlog`)).toBe(id)
    expect(currentProjectId('#/portefeuille')).toBeNull()
    expect(currentProjectId(`#/seances/${id}`)).toBeNull()
  })
})

describe('défilement au changement d’adresse (audit U03)', () => {
  it('ne bouge pas quand seul un paramètre change (fiche, vue, filtre)', () => {
    expect(scrollTarget('#/projets/a/planning', '#/projets/a/planning?tache=t', undefined)).toBeNull()
    expect(scrollTarget('#/?vue=priorisation', '#/?vue=priorisation&axe=risque', 300)).toBeNull()
  })
  it('remonte en haut pour un nouvel écran', () => {
    expect(scrollTarget('#/tableau-de-bord', '#/projets/a', undefined)).toBe(0)
  })
  it('retrouve la position d’une entrée déjà vue (Retour, Suivant)', () => {
    expect(scrollTarget('#/projets/a', '#/tableau-de-bord', 1217)).toBe(1217)
  })
  it('screenOf retire les paramètres', () => {
    expect(screenOf('#/projets/a/planning?tache=t')).toBe('#/projets/a/planning')
    expect(screenOf('')).toBe('#/')
  })
})

describe('adresse d’une story ouverte (audit du 16/11)', () => {
  it('ajoute, remplace et retire « story= » sans toucher à la vue', () => {
    expect(withStory('#/projets/p/agile?vue=backlog', 's1')).toBe('#/projets/p/agile?vue=backlog&story=s1')
    expect(withStory('#/projets/p/agile?vue=backlog&story=s1', 's2')).toBe('#/projets/p/agile?vue=backlog&story=s2')
    expect(withStory('#/projets/p/agile?vue=backlog&story=s1', null)).toBe('#/projets/p/agile?vue=backlog')
    expect(withStory('#/projets/p/agile?story=s1', null)).toBe('#/projets/p/agile')
  })
})

describe('parentOf (0.7.2)', () => {
  it('donne le parent des écrans de détail, rien pour un écran du menu', () => {
    expect(parentOf({ page: 'request', id: 'x' })).toEqual({ href: '#/demandes', label: 'Demandes' })
    expect(parentOf({ page: 'team', id: 'x' })?.label).toBe('Équipes')
    expect(parentOf({ page: 'committees', id: 'x' })?.href).toBe('#/comites')
    expect(parentOf({ page: 'committees' })).toBeNull()
    expect(parentOf({ page: 'project-plan', id: 'x' })?.href).toBe('#/')
    expect(parentOf({ page: 'lineup' })).toBeNull()
  })
})

describe('isWide (0.7.2)', () => {
  it('aucun écran plein largeur déclaré à ce jour : le cadre pose la largeur de page partout', () => {
    expect(routesFor(true).filter((r) => r.wide)).toEqual([])
    expect(isWide({ page: 'planning' })).toBe(false)
    expect(isWide({ page: 'project-plan', id: 'x' })).toBe(false)
  })
})
