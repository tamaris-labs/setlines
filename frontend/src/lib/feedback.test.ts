import { describe, expect, it } from 'vitest'

import { editorMail } from './feedback'

describe('editorMail', () => {
  it('prépare un courriel encodé, avec la version, sans dépasser la taille d’un lien', () => {
    const url = editorMail('contact@setlines.fr', '0.1.0', 'Gantt & jalons', '# Retour\n' + 'x'.repeat(5000))
    expect(url.startsWith('mailto:contact@setlines.fr?subject=%5BSetlines%5D%20Gantt%20%26%20jalons&body=')).toBe(true)
    expect(decodeURIComponent(url.split('body=')[1])).toContain('— Setlines 0.1.0')
    expect(url.length).toBeLessThan(6000)
  })
})
