import { describe, expect, it } from 'vitest'

import { backlogSummary, dryKey, sourceNotice } from './importSource'

describe('sourceNotice', () => {
  it('names the tool recognised from the headers', () => {
    expect(sourceNotice('jira')).toBe('Export Jira reconnu')
    expect(sourceNotice('redmine')).toBe('Export Redmine reconnu')
    expect(sourceNotice('openproject')).toBe('Export OpenProject reconnu')
    expect(sourceNotice('linear')).toBe('Export Linear reconnu')
    expect(sourceNotice('github')).toBe('Export GitHub Issues reconnu')
  })
  it('says nothing for an ordinary file', () => {
    expect(sourceNotice(null)).toBeNull()
    expect(sourceNotice(undefined)).toBeNull()
    expect(sourceNotice('autre')).toBeNull()
  })
})

describe('backlogSummary', () => {
  it('counts what the dry report found, without empty parts', () => {
    expect(backlogSummary({ imported: 1, epics_created: 0, epics_reused: 0, assigned: 0, assigned_as_text: 0 })).toBe('1 story à reprendre')
    expect(backlogSummary({ imported: 12, epics_created: 2, epics_reused: 1, assigned: 4, assigned_as_text: 1 })).toBe(
      '12 stories à reprendre · Epics créées : 2 · Epics retrouvées : 1 · Assignés rapprochés d’un membre : 4 · Assignés gardés en texte : 1',
    )
  })
})

describe('dryKey', () => {
  const file = new File(['a'], 'a.csv', { lastModified: 1 })
  it('changes with the mapping or the destination, so a stale dry report is dropped', () => {
    expect(dryKey(file, { name: 0 }, 'new')).toBe(dryKey(file, { name: 0 }, 'new'))
    expect(dryKey(file, { name: 0 }, 'new')).not.toBe(dryKey(file, { name: 1 }, 'new'))
    expect(dryKey(file, { name: 0 }, 'new')).not.toBe(dryKey(file, { name: 0 }, 'existing'))
    expect(dryKey(null)).toBe(dryKey(null))
  })
})
