// Écran de démarrage (#448) : prépare l'écran posé dans index.html avant le code de l'application,
// pour qu'il parle la bonne langue dès sa première image (script classique async : aucun
// script en ligne, CSP). Langue : même ordre que src/lib/i18n.ts (adresse ?lang=, choix gardé,
// langue du navigateur). L'écran est retiré par src/lib/demarrage.ts quand l'application est prête.
;(function () {
  var ecran = document.getElementById('sl-demarrage')
  if (!ecran) return
  function lire(f) {
    try {
      return f()
    } catch (e) {
      return null
    }
  }
  function valide(v) {
    return v === 'fr' || v === 'en' || v === 'pseudo'
  }
  var url = lire(function () {
    return new URLSearchParams(location.search).get('lang')
  })
  var garde = lire(function () {
    return localStorage.getItem('setline.lang')
  })
  var langues = navigator.languages && navigator.languages.length ? navigator.languages : [navigator.language || '']
  var nav = ''
  for (var i = 0; i < langues.length; i++) {
    if (/^(fr|en)(-|$)/i.test(langues[i])) {
      nav = langues[i]
      break
    }
  }
  var choix = valide(url) ? url : valide(garde) ? garde : /^en(-|$)/i.test(nav) ? 'en' : 'fr'
  var en = choix === 'en'
  if (en) document.documentElement.lang = 'en'

  // Thème des préférences ; animation jouée une fois par session, ensuite le logo fixe
  var theme = lire(function () {
    return localStorage.getItem('setline.theme')
  })
  ecran.setAttribute('data-theme', theme === 'dark' ? 'dark' : 'light')
  // Première visite de la session (0.3.0, choix du 24/11) : l'animation se joue dès la première
  // image et reste au moins une seconde, même si l'application est déjà prête (src/lib/demarrage.ts)
  if (
    lire(function () {
      return sessionStorage.getItem('setline.demarrage')
    })
  )
    ecran.classList.add('sl-dem-fixe')
  else {
    ecran.classList.add('sl-dem-joue')
    ecran.setAttribute('data-debut', String(Date.now()))
    lire(function () {
      sessionStorage.setItem('setline.demarrage', '1')
    })
  }

  // Démonstration ou essai, d'après l'adresse (demo.setlines.fr, essai.setlines.fr)
  var premier = String(location.hostname || '').split('.')[0]
  var mention = premier === 'demo' ? (en ? 'Demo' : 'Démonstration') : premier === 'essai' ? (en ? 'Trial' : 'Essai') : ''
  var slogan = document.getElementById('sl-dem-slogan')
  if (slogan && en) slogan.textContent = 'Catch the wave at the right moment.'
  var etiquette = document.getElementById('sl-dem-mention')
  if (etiquette) etiquette.textContent = mention
  // Annonce écrite après coup, pour que les lecteurs d'écran la lisent
  var annonce = document.getElementById('sl-dem-annonce')
  var dit = (en ? 'Loading Setlines' : 'Chargement de Setlines') + (mention ? ', ' + mention.toLowerCase() : '')
  if (annonce)
    setTimeout(function () {
      annonce.textContent = dit
    }, 450)
})()
