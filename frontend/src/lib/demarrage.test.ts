// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import html from '../../index.html?raw'
import script from '../../public/demarrage.js?raw'
import { finDemarrage, MIN_JOUE, MIN_JOUE_TELEPHONE, minJoue } from './demarrage'

describe('animation de démarrage au téléphone (retour du propriétaire, 0.3.1)', () => {
  const media = (phone: boolean) => ({ matchMedia: (q: string) => ({ matches: phone && q.includes('64rem') }) as MediaQueryList })
  it('plus lente et plus longue au téléphone, inchangée sur ordinateur', () => {
    expect(minJoue(media(true))).toBe(MIN_JOUE_TELEPHONE)
    expect(minJoue(media(false))).toBe(MIN_JOUE)
    expect(minJoue(undefined)).toBe(MIN_JOUE)
    expect(html).toContain('@media (width < 64rem), (pointer: coarse) { .sl-dem { --k: 1.8; } }')
    // Toutes les durées suivent le multiplicateur ; la réduction du mouvement coupe toujours tout
    expect(html).not.toMatch(/animation: sl-dem-(leve|paru|epais|lum|eclat|ombre|monte|trace) \.?[0-9]/)
    expect(html).toContain('@media (prefers-reduced-motion: reduce) { .sl-dem-contenu * { animation: none !important; } }')
  })
})

// public/demarrage.js joué comme dans la page, avec l'adresse et la langue du navigateur voulues
const prepare = ({ host = 'localhost', search = '', langs = ['fr-FR'] } = {}) =>
  new Function('location', 'navigator', script)({ hostname: host, search }, { languages: langs, language: langs[0] })

const $ = (id: string) => document.getElementById(id)!

beforeEach(() => {
  document.body.innerHTML = html.slice(html.indexOf('<body>') + 6, html.indexOf('</body>'))
  document.documentElement.lang = 'fr'
  vi.useFakeTimers()
})

afterEach(() => {
  sessionStorage.clear()
  localStorage.clear()
  vi.useRealTimers()
})

describe('écran de démarrage', () => {
  it('index.html charge son script juste après l’écran, sans attendre l’application', () => {
    expect(html.indexOf('src="/demarrage.js" async')).toBeGreaterThan(html.indexOf('id="sl-demarrage"'))
    // async, juste après l'écran : il s'exécute dès qu'il arrive, sans attendre le code de l'application
  })

  it('nomme la démonstration et l’essai d’après l’adresse, rien ailleurs', () => {
    prepare({ host: 'demo.setlines.fr' })
    expect($('sl-dem-mention').textContent).toBe('Démonstration')
    prepare({ host: 'essai.setlines.fr' })
    expect($('sl-dem-mention').textContent).toBe('Essai')
    prepare({ host: 'projets.ville.fr' })
    expect($('sl-dem-mention').textContent).toBe('')
  })

  it('joue l’animation une fois par session, puis montre le logo fixe', () => {
    prepare()
    expect($('sl-demarrage').classList.contains('sl-dem-fixe')).toBe(false)
    document.body.innerHTML = html.slice(html.indexOf('<body>') + 6, html.indexOf('</body>'))
    prepare()
    expect($('sl-demarrage').classList.contains('sl-dem-fixe')).toBe(true)
  })

  it('prend le thème des préférences et annonce le chargement aux lecteurs d’écran', () => {
    localStorage.setItem('setline.theme', 'dark')
    prepare()
    expect($('sl-demarrage').dataset.theme).toBe('dark')
    expect($('sl-dem-annonce').textContent).toBe('')
    vi.advanceTimersByTime(500)
    expect($('sl-dem-annonce').textContent).toBe('Chargement de Setlines')
  })

  it('parle anglais dès la première image : navigateur anglais, ?lang=en ou choix gardé', () => {
    for (const run of [() => prepare({ langs: ['en-US'] }), () => prepare({ search: '?lang=en' }), () => (localStorage.setItem('setline.lang', 'en'), prepare())]) {
      document.body.innerHTML = html.slice(html.indexOf('<body>') + 6, html.indexOf('</body>'))
      run()
      expect($('sl-dem-slogan').textContent).toBe('Catch the wave at the right moment.')
      expect(document.documentElement.lang).toBe('en')
      localStorage.clear()
    }
    prepare({ host: 'demo.setlines.fr', langs: ['en-GB'] })
    vi.advanceTimersByTime(500)
    expect($('sl-dem-mention').textContent).toBe('Demo')
    expect($('sl-dem-annonce').textContent).toBe('Loading Setlines, demo')
  })

  it('le choix gardé l’emporte sur la langue du navigateur', () => {
    localStorage.setItem('setline.lang', 'fr')
    prepare({ langs: ['en-US'] })
    expect($('sl-dem-slogan').textContent).toBe('Prendre la vague au bon moment.')
  })

  it('première visite de la session : jouée dès la première image, au moins MIN_JOUE ms', () => {
    prepare()
    expect($('sl-demarrage').classList.contains('sl-dem-joue')).toBe(true)
    expect(html).toContain('.sl-dem.sl-dem-joue { --t: 0s; }')
    finDemarrage() // application prête tout de suite : l'écran reste
    vi.advanceTimersByTime(MIN_JOUE - 100)
    expect($('sl-demarrage')).not.toBeNull()
    vi.advanceTimersByTime(400)
    expect($('sl-demarrage')).toBeNull()
  })

  it('visite suivante : disparaît dès que l’application est prête', () => {
    sessionStorage.setItem('setline.demarrage', '1')
    prepare()
    expect($('sl-demarrage').classList.contains('sl-dem-joue')).toBe(false)
    finDemarrage()
    vi.advanceTimersByTime(300)
    expect($('sl-demarrage')).toBeNull()
  })
})
