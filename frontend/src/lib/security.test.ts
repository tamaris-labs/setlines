import { describe, expect, it } from 'vitest'

import { ago, device, methodLabel } from './security'
import { setDictForTests, setLangForTests } from './i18n'
import { EN } from './locales/en'

describe('device', () => {
  it('reconnaît navigateur et système', () => {
    expect(device('Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:131.0) Gecko/20100101 Firefox/131.0')).toBe('Firefox sur Windows')
    expect(device('Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15')).toBe('Safari sur macOS')
    expect(device('Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 CriOS/129.0 Mobile/15E148 Safari/604.1')).toBe('Chrome sur iOS')
    expect(device('Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 Chrome/130.0 Safari/537.36 Edg/130.0')).toBe('Edge sur Windows')
    expect(device('Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/130.0 Mobile Safari/537.36')).toBe('Chrome sur Android')
  })
  it('reste lisible sans information', () => {
    expect(device(null)).toBe('Appareil inconnu')
    expect(device('outil-maison/1.0')).toBe('outil-maison/1.0')
  })
})

describe('ago', () => {
  const now = new Date('2026-10-25T12:00:00Z').getTime()
  it('donne une durée courte, puis une date', () => {
    expect(ago('2026-10-25T11:59:30Z', now)).toBe('à l’instant')
    expect(ago('2026-10-25T11:48:00Z', now)).toBe('il y a 12 min')
    expect(ago('2026-10-25T09:00:00Z', now)).toBe('il y a 3 h')
    expect(ago('2026-10-20T09:00:00Z', now)).toContain('2026')
    expect(ago(null, now)).toBe('—')
  })
})

describe('méthode de connexion du journal', () => {
  it('se traduit en anglais, valeurs connues comprises', () => {
    setLangForTests('en')
    setDictForTests(EN)
    try {
      expect(methodLabel('démonstration')).toBe('demo')
      expect(methodLabel('second facteur')).toBe('second factor')
      expect(methodLabel('lien par courriel + passkey')).toBe('email link + passkey')
    } finally {
      setLangForTests('fr')
    }
  })
})
