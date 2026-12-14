/**
 * Exports rejoués sur les bibliothèques (B-07, rc.25) : jsPDF 4 et pptxgenjs 4 produisent encore
 * un PDF lisible avec les appels de download.ts (le PowerPoint, version Pro : src/pro/pptx.test.ts).
 */
import { describe, expect, it } from 'vitest'

// PNG 1 × 1 transparent
const PNG =
  'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=='

const text = (bytes: ArrayBuffer) => new TextDecoder('latin1').decode(new Uint8Array(bytes))

describe('exports rejoués', () => {
  it('PDF A4 paysage avec image (pngToPdf)', async () => {
    const { jsPDF } = await import('jspdf')
    const doc = new jsPDF({ orientation: 'landscape', unit: 'mm', format: 'a4' })
    doc.setProperties({ title: 'Portefeuille', creator: 'Setlines' })
    doc.addImage(PNG, 'PNG', 0, 0, 297, 210, undefined, 'FAST')
    const pdf = text(doc.output('arraybuffer'))
    expect(pdf.startsWith('%PDF-')).toBe(true)
    expect(pdf).toContain('/Title (Portefeuille)')
    expect(pdf).toContain('/Subtype /Image')
  })

  it('PDF de plusieurs pages 16:9 (pagesToPdf)', async () => {
    const { jsPDF } = await import('jspdf')
    const W = 338.67
    const H = 190.5
    const doc = new jsPDF({ orientation: 'landscape', unit: 'mm', format: [W, H] })
    for (let i = 0; i < 3; i++) {
      if (i) doc.addPage([W, H], 'landscape')
      doc.addImage(PNG, 'PNG', 0, 0, W, H, undefined, 'FAST')
    }
    expect(doc.getNumberOfPages()).toBe(3)
    expect(text(doc.output('arraybuffer')).match(/\/Type \/Page\b/g)).toHaveLength(3)
  })

})
