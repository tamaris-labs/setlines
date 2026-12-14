// Icônes de la démonstration et de l'essai (0.1.14) : l'icône de Setlines barrée en travers
// d'un bandeau « DÉMO » ou « ESSAI ». Une instance installée chez un client garde l'icône seule.
// Rejouer après un changement de l'icône :
//   docker run --rm -v <frontend>:/v -v <node_modules avec playwright>:/v/node_modules -w /v \
//     mcr.microsoft.com/playwright:v1.48.2-noble node scripts/icones-instance.mjs
import { chromium } from 'playwright'
import fs from 'node:fs'

const DIR = 'public/icons'
// Couleurs des jetons (tokens.css) : houle pour la démo, calme pour l'essai
const VARIANTES = { demo: ['DÉMO', '#9a5b12'], essai: ['ESSAI', '#2f6b47'] }
const SOURCES = [
  ['icon-192.png', 192, false],
  ['icon-512.png', 512, false],
  ['maskable-512.png', 512, true],
  ['apple-touch-icon.png', 180, false],
]

const b = await chromium.launch()
const p = await b.newPage()
for (const [suffix, [texte, couleur]] of Object.entries(VARIANTES)) {
  for (const [nom, taille, maskable] of SOURCES) {
    const src = 'data:image/png;base64,' + fs.readFileSync(`${DIR}/${nom}`).toString('base64')
    const png = await p.evaluate(
      async ({ src, taille, maskable, texte, couleur }) => {
        const img = new Image()
        img.src = src
        await img.decode()
        const c = document.createElement('canvas')
        c.width = c.height = taille
        const g = c.getContext('2d')
        g.drawImage(img, 0, 0, taille, taille)
        // Bandeau en travers du bas de l'icône, dans la zone sûre d'une icône adaptative
        const h = taille * (maskable ? 0.15 : 0.18)
        g.save()
        g.translate(taille / 2, taille * (maskable ? 0.71 : 0.79))
        g.rotate(-Math.PI / 14)
        g.fillStyle = couleur
        g.fillRect(-taille, -h / 2, taille * 2, h)
        g.fillStyle = '#ffffff'
        g.font = `700 ${Math.round(h * 0.62)}px sans-serif`
        g.textAlign = 'center'
        g.textBaseline = 'middle'
        g.fillText(texte, 0, h * 0.04)
        g.restore()
        return c.toDataURL('image/png').split(',')[1]
      },
      { src, taille, maskable, texte, couleur },
    )
    const sortie = nom.replace('.png', `-${suffix}.png`)
    fs.writeFileSync(`${DIR}/${sortie}`, Buffer.from(png, 'base64'))
    console.log(sortie)
  }
}
await b.close()
