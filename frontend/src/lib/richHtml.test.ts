// @vitest-environment jsdom
import { describe, expect, it } from 'vitest'

import { legacyToHtml, safeHtml, toHtml } from './richHtml'
import { excerpt, isHtml, plainText } from './richText'

const ID = '0b6c2c3e-1f0a-4c55-9a39-3d2a5c1e7f10'

describe('texte enrichi en HTML (0.1.14, éditeur TipTap)', () => {
  it('convertit un texte saisi avant l’éditeur', () => {
    expect(legacyToHtml(`## Titre\nUn <b>texte</b>\nsuite\n\n- **un**\n![photo](piece:${ID})`)).toBe(
      `<h3>Titre</h3><p>Un &lt;b&gt;texte&lt;/b&gt;<br>suite</p><ul><li><p><strong>un</strong></p></li></ul><p><img src="/api/attachments/${ID}" alt="photo"></p>`,
    )
    expect(toHtml('<p>déjà</p>')).toBe('<p>déjà</p>')
    expect(isHtml('<p>x</p>')).toBe(true)
    expect(isHtml('3 < 4')).toBe(false)
  })
  it('ne laisse passer ni script, ni gestionnaire, ni lien dangereux, ni image extérieure', () => {
    const html = safeHtml(
      '<p onclick="alert(1)">a<script>alert(1)</script><a href="javascript:alert(1)">x</a>' +
        '<img src="https://ailleurs.fr/i.png"><img src="x" onerror="alert(1)"><iframe src="https://a.fr"></iframe></p>',
    )
    expect(html).not.toMatch(/script|onclick|onerror|javascript|iframe|ailleurs/)
    expect(html).toContain('<a>x</a>')
  })
  it('garde la mise en page de l’éditeur, les liens sûrs et les images rangées', () => {
    const html = safeHtml(
      `<h2 style="text-align: center; position: fixed">T</h2><p><span style="color: var(--sl-rough)">r</span>` +
        `<span style="color: red">x</span><a href="https://a.fr">l</a></p><img src="/api/attachments/${ID}" alt="p">` +
        '<ul data-type="taskList"><li data-checked="true"><label><input type="checkbox" checked></label><div><p>fait</p></div></li></ul>',
    )
    expect(html).toContain('<h2 style="text-align: center">T</h2>')
    expect(html).toContain('<span style="color: var(--sl-rough)">r</span>')
    expect(html).toContain('<span>x</span>')
    expect(html).toContain('<a href="https://a.fr" target="_blank" rel="noopener noreferrer nofollow" title="S’ouvre dans un nouvel onglet">l<span class="sr-only"> (nouvel onglet)</span></a>')
    expect(html).toContain(`src="/api/attachments/${ID}"`)
    expect(html).toMatch(/<input type="checkbox" checked="" disabled="">/)
  })
  it('met en avant les mentions', () => {
    expect(safeHtml('<p>Merci @Julie Bernard !</p>', ['Julie Bernard'])).toBe('<p>Merci <span class="sl-mention">@Julie Bernard</span> !</p>')
  })
  it('donne le texte simple d’un HTML', () => {
    expect(plainText('<h1>Titre</h1><p><strong>a</strong> &amp; b</p><ul><li><p>un</p></li></ul>')).toBe('Titre\na & b\n- un')
    expect(excerpt('<p>Relever</p><p>les cotes</p>')).toBe('Relever les cotes')
  })
})
