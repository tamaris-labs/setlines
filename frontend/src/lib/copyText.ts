interface CopyEnv {
  clipboard?: { writeText: (text: string) => Promise<void> }
  doc: {
    createElement: (tag: 'textarea') => { value: string; style: object; setAttribute: (k: string, v: string) => void; select: () => void; remove: () => void }
    body: { appendChild: (node: never) => unknown }
    execCommand: (command: string) => boolean
  }
}

const browser = (): CopyEnv => ({
  // Hors https (intranet, kit d'installation), `navigator.clipboard` n'existe pas
  clipboard: typeof navigator !== 'undefined' && window.isSecureContext ? navigator.clipboard : undefined,
  doc: document as unknown as CopyEnv['doc'],
})

/**
 * Copie un texte : presse-papiers du navigateur, ou à défaut un champ sélectionné le temps d'une
 * copie (audit 0.1.10, A3). Dit si la copie a réussi, pour que l'écran l'annonce dans les deux cas.
 */
export async function copyText(text: string, env: CopyEnv = browser()): Promise<boolean> {
  if (env.clipboard) {
    try {
      await env.clipboard.writeText(text)
      return true
    } catch {
      // Refus du navigateur : on tente le repli
    }
  }
  try {
    const field = env.doc.createElement('textarea')
    field.value = text
    field.setAttribute('readonly', '')
    Object.assign(field.style, { position: 'fixed', top: '0', left: '0', opacity: '0' })
    env.doc.body.appendChild(field as never)
    field.select()
    const done = env.doc.execCommand('copy')
    field.remove()
    return done
  } catch {
    return false
  }
}
