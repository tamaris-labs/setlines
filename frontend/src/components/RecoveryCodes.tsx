import { useEffect, useRef } from 'react'

import { tr } from '../lib/i18n'
import { Button } from './ui/Button'
import { toast } from './ui/toast'

/**
 * Codes de secours montrés une seule fois (double facteur, première passkey) : à noter avant
 * « C'est noté ». Le parent ne rafraîchit le compte qu'à ce moment-là, sinon l'écran qui exigeait
 * le second facteur se lèverait et démonterait les codes (panel front du 03/12).
 */
export function RecoveryCodes({ codes, hint, onDone }: { codes: string[]; hint: string; onDone: () => void }) {
  const title = useRef<HTMLElement>(null)
  useEffect(() => title.current?.focus(), [])
  return (
    <div className="flex flex-col gap-2 rounded-ui-sm border border-swell/40 bg-swell/10 p-4">
      <strong ref={title} tabIndex={-1} className="outline-none">{tr('Codes de secours : notez-les maintenant, ils ne seront plus affichés.')}</strong>
      <span className="text-muted">{hint}</span>
      <ul className="m-0 grid list-none grid-cols-2 gap-x-6 gap-y-1 p-0 font-data sm:grid-cols-5">
        {codes.map((c) => (
          <li key={c}>{c}</li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2">
        <Button
          size="sm"
          onClick={() =>
            navigator.clipboard?.writeText(codes.join('\n')).then(
              () => toast.success(tr('Codes copiés')),
              () => toast.error(tr('Copie impossible : recopiez-les')),
            )
          }
        >{tr('Copier les codes')}</Button>
        <Button size="sm" variant="ghost" onClick={onDone}>{tr('C’est noté')}</Button>
      </div>
    </div>
  )
}
