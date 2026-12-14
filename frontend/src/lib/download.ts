/**
 * Téléchargements côté navigateur : palette lue dans les jetons, SVG converti en image ou en PDF.
 * (La mise en page elle-même est dans `exports.ts`, module pur et testé.)
 */
import type { Palette } from './exports'
import { tr } from './i18n'
import { PRODUIT } from './produit'

/** Palette d'impression : les jetons du style courant, toujours en clair. */
export function printPalette(): Palette {
  const probe = document.createElement('div')
  probe.dataset.style = document.documentElement.dataset.style ?? 'registre'
  probe.dataset.theme = 'light'
  probe.style.display = 'none'
  document.body.appendChild(probe)
  const css = getComputedStyle(probe)
  const v = (name: string) => css.getPropertyValue(`--sl-${name}`).trim()
  const palette: Palette = {
    bg: v('surface'),
    surface: v('surface'),
    sunken: v('sunken'),
    line: v('line'),
    ink: v('ink'),
    muted: v('muted'),
    accent: v('accent'),
    calm: v('calm'),
    swell: v('swell'),
    rough: v('rough'),
    fontBody: tr('{v}, sans-serif', { v: v('font-body') }),
    fontDisplay: tr('{v}, serif', { v: v('font-display') }),
  }
  probe.remove()
  return palette
}

export function download(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

/** Dessine le SVG sur un canevas (×2 pour la netteté) et renvoie l'image PNG. */
export async function svgToPng(svg: string, width: number, height: number, scale = 2): Promise<Blob> {
  const url = URL.createObjectURL(new Blob([svg], { type: 'image/svg+xml;charset=utf-8' }))
  try {
    const img = new Image()
    img.decoding = 'async'
    await new Promise<void>((resolve, reject) => {
      img.onload = () => resolve()
      img.onerror = () => reject(new Error(tr('L\'image n\'a pas pu être produite')))
      img.src = url
    })
    const canvas = document.createElement('canvas')
    canvas.width = width * scale
    canvas.height = height * scale
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error(tr('Canevas indisponible'))
    ctx.scale(scale, scale)
    ctx.drawImage(img, 0, 0, width, height)
    return await new Promise<Blob>((resolve, reject) =>
      canvas.toBlob((b) => (b ? resolve(b) : reject(new Error(tr('L\'image n\'a pas pu être produite')))), 'image/png'),
    )
  } finally {
    URL.revokeObjectURL(url)
  }
}

/** PDF d'une page A4 paysage contenant l'image (chargé à la demande : jsPDF est lourd). */
export async function pngToPdf(png: Blob, title: string): Promise<Blob> {
  const { jsPDF } = await import('jspdf')
  const doc = new jsPDF({ orientation: 'landscape', unit: 'mm', format: 'a4' })
  doc.setProperties({ title, creator: PRODUIT })
  const dataUrl = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result as string)
    reader.onerror = () => reject(new Error(tr('Lecture de l’image impossible')))
    reader.readAsDataURL(png)
  })
  // Compression de l'image : quelques centaines de ko au lieu de dizaines de Mo
  doc.addImage(dataUrl, 'PNG', 0, 0, 297, 210, undefined, 'FAST')
  return doc.output('blob')
}

export function csvBlob(csv: string): Blob {
  return new Blob([csv], { type: 'text/csv;charset=utf-8' })
}

const asDataUrl = (blob: Blob) =>
  new Promise<string>((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result as string)
    reader.onerror = () => reject(new Error(tr('Lecture de l’image impossible')))
    reader.readAsDataURL(blob)
  })

/** Plusieurs pages 16:9 (SVG) en un PDF. */
export async function pagesToPdf(pages: { svg: string; width: number; height: number }[], title: string): Promise<Blob> {
  const { jsPDF } = await import('jspdf')
  const W = 338.67
  const H = 190.5
  const doc = new jsPDF({ orientation: 'landscape', unit: 'mm', format: [W, H] })
  doc.setProperties({ title, creator: PRODUIT })
  for (let i = 0; i < pages.length; i++) {
    if (i) doc.addPage([W, H], 'landscape')
    const png = await svgToPng(pages[i].svg, pages[i].width, pages[i].height, 1.5)
    doc.addImage(await asDataUrl(png), 'PNG', 0, 0, W, H, undefined, 'FAST')
  }
  return doc.output('blob')
}
