import { describe, expect, it, vi } from 'vitest'

import { describeError, describeIssues, fieldIssue, looseIssues, notifyError } from './apiError'

describe('erreurs de l’API', () => {
  it('garde un refus métier tel quel', () => {
    expect(describeError(409, 'Ce sprint est clos', 'x')).toBe('Ce sprint est clos')
  })
  it('traduit une erreur de validation structurée', () => {
    const detail = [{ type: 'uuid_parsing', loc: ['body', 'sprint_id'], msg: 'Input should be a valid UUID' }]
    expect(describeError(422, detail, 'x')).toBe('Enregistrement refusé — sprint : choix invalide')
  })
  it('reprend nos propres messages de validation', () => {
    const detail = [{ type: 'value_error', loc: ['body'], msg: 'Value error, La fin prévue ne peut pas précéder le début' }]
    expect(describeError(422, detail, 'x')).toBe('Enregistrement refusé — La fin prévue ne peut pas précéder le début')
  })
  it('ne montre jamais un chemin technique', () => {
    expect(describeError(500, null, '500 sur /x')).not.toContain('/x')
  })
  it('dit le délai d’attente d’un 429, même quand le serveur donne un texte', () => {
    expect(describeError(429, 'Trop de demandes', 'x', 30)).toContain('30')
  })
})

const toastError = vi.hoisted(() => vi.fn())
vi.mock('sonner', () => ({ toast: { error: toastError } }))

describe('gabarits des refus (0.8.1)', () => {
  it('remplit le gabarit d’un refus à valeur insérée', () => {
    const detail = { template: 'Fichier trop lourd : {limit} Mo au plus', params: { limit: '25' } }
    expect(describeError(413, detail, 'repli')).toBe('Fichier trop lourd : 25 Mo au plus')
    expect(describeIssues(413, detail, null)).toEqual([{ text: 'Fichier trop lourd : 25 Mo au plus' }])
  })
})

describe('erreurs par champ (0.7.1)', () => {
  it('range une erreur de validation sous son champ', () => {
    const detail = [{ type: 'missing', loc: ['body', 'due_date'], msg: 'Field required' }]
    expect(describeIssues(422, detail, null)).toEqual([{ field: 'due_date', text: 'à renseigner' }])
  })
  it('laisse sans champ un validateur de modèle', () => {
    const detail = [{ type: 'value_error', loc: ['body'], msg: 'Value error, La fin prévue ne peut pas précéder le début' }]
    expect(describeIssues(422, detail, null)).toEqual([{ text: 'La fin prévue ne peut pas précéder le début' }])
  })
  it('suit l’en-tête du champ fautif', () => {
    expect(describeIssues(422, 'Ce sprint est clos', 'sprint_id')).toEqual([{ field: 'sprint_id', text: 'Ce sprint est clos' }])
    expect(describeIssues(409, 'Ce sprint est clos', null)).toEqual([{ text: 'Ce sprint est clos' }])
  })
  it('donne l’erreur d’un champ, et le reste en bandeau avec le nom du champ', () => {
    const error = { message: 'x', issues: [{ field: 'due_date', text: 'date invalide' }, { field: 'cost', text: 'nombre attendu' }, { text: 'Refus global' }] }
    expect(fieldIssue(error, 'due_date')).toBe('date invalide')
    expect(fieldIssue(error, 'name')).toBeUndefined()
    expect(looseIssues(error, ['due_date'])).toEqual([{ text: 'cost : nombre attendu' }, { text: 'Refus global' }])
  })
  it('rend le message d’une erreur sans liste', () => {
    expect(looseIssues(new Error('Panne'), [])).toEqual([{ text: 'Panne' }])
    expect(looseIssues(null, [])).toEqual([])
  })
  it('notifie une erreur, jamais un motif refusé ni une session expirée', () => {
    notifyError({ declined: true, message: 'x' })
    notifyError({ status: 401, message: 'x' })
    expect(toastError).not.toHaveBeenCalled()
    notifyError(new Error('Refusé'))
    expect(toastError).toHaveBeenCalledWith('Refusé', expect.objectContaining({ duration: Infinity, closeButton: true, id: 'erreur:Refusé' }))
  })
})
