import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type Method } from '../api'
import { Badge } from './ui/Badge'
import { Button } from './ui/Button'
import { Dialog, DialogClose, DialogContent } from './ui/Dialog'
import { Select } from './ui/Field'
import { tr } from '../lib/i18n'
import { METHODS, methodName } from '../lib/method'

/**
 * Méthode d'un projet : choisie à la création, fixe ensuite (décision du 30 octobre). Seul
 * l'administrateur peut la changer, après l'aperçu de ce que devient le travail existant.
 */
export function MethodControl({ projectId, method, admin, onConvert }: { projectId: string; method: Method; admin: boolean; onConvert: (to: Method) => void }) {
  const [open, setOpen] = useState(false)
  const [to, setTo] = useState<Method>(method === 'scrum' ? 'waterfall' : 'scrum')
  const preview = useQuery({ queryKey: ['method-change', projectId, to], queryFn: () => api.project.methodChange(projectId, to), enabled: open })
  return (
    <span className="inline-flex items-center gap-1.5">
      <Badge>{methodName(method)}</Badge>
      {admin && (
        <Dialog open={open} onOpenChange={setOpen}>
          <Button size="sm" variant="ghost" onClick={() => setOpen(true)}>{tr('Changer la méthode…')}</Button>
          <DialogContent title={tr('Changer la méthode du projet')} description={tr('Réservé à l\'administrateur. Rien n\'est supprimé ; la conversion est journalisée.')}>
            <div className="flex flex-col gap-3">
              <label className="flex flex-col gap-1">
                <span className="text-muted">{tr('Nouvelle méthode')}</span>
                <Select value={to} onChange={(e) => setTo(e.target.value as Method)}>
                  {METHODS
                    .filter((m) => m !== method)
                    .map((m) => (
                      <option key={m} value={m}>
                        {methodName(m)}
                      </option>
                    ))}
                </Select>
              </label>
              <div className="rounded-ui-sm border border-swell/40 bg-swell/10 p-3">
                <strong className="font-semibold">
                  {methodName(method)} → {methodName(to)}
                </strong>
                {preview.data ? (
                  <ul className="m-0 mt-1.5 flex flex-col gap-1 pl-4">
                    {preview.data.effects.map((e) => (
                      <li key={e}>{e}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="m-0 mt-1 text-muted">{preview.isError ? (preview.error as Error).message : tr('Calcul de l’aperçu…')}</p>
                )}
              </div>
              <div className="flex justify-end gap-2">
                <DialogClose asChild>
                  <Button variant="ghost">{tr('Annuler')}</Button>
                </DialogClose>
                <Button
                  disabled={!preview.data}
                  onClick={() => {
                    onConvert(to)
                    setOpen(false)
                  }}
                >{tr('Convertir en {methodLabel}', { methodLabel: methodName(to) })}</Button>
              </div>
            </div>
          </DialogContent>
        </Dialog>
      )}
    </span>
  )
}
