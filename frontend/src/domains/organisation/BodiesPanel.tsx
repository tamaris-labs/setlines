import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type GoverningBody } from '../../api'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { Input } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

const key = ['admin-bodies']

type Row = { id?: string; name: string; active: boolean }

/**
 * Instances de décision (0.5.3) : option coupée par défaut, quelle que soit la taille. Activée,
 * un arbitrage peut être adressé à une instance (« Bureau municipal », « Comité de direction »)
 * au lieu d'une personne ; il se rend en séance d'un comité de cette instance, en son nom. Une
 * instance retirée est désactivée, jamais supprimée : ses arbitrages gardent son nom.
 */
export function BodiesPanel() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: key, queryFn: api.bodies.admin, retry: false })
  const [draft, setDraft] = useState<Row[] | null>(null)
  const [name, setName] = useState('')
  const save = useMutation({
    mutationFn: api.bodies.set,
    onSuccess: (d) => {
      qc.setQueryData(key, d)
      void qc.invalidateQueries({ queryKey: ['bodies'] })
      setDraft(null)
      toast.success(tr('Instances de décision enregistrées'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const d = query.data
  if (!d) return null
  const rows: Row[] = draft ?? d.bodies.map((b: GoverningBody) => ({ id: b.id, name: b.name, active: b.active }))
  // Une instance existante garde sa ligne : son nom vide est refusé par le serveur, pas retiré en silence
  const send = (enabled: boolean, list: Row[]) => save.mutate({ enabled, bodies: list.filter((r) => r.id || r.name.trim()) })
  return (
    <Card>
      <CardHeader
        title={tr('Instances de décision')}
        subtitle={tr('Pour une organisation qui tient des instances permanentes (bureau, comité de direction) : un arbitrage leur est adressé, et se rend en séance, au nom de l’instance. Sans cette option, rien ne change.')}
      />
      <div className="flex flex-col gap-3 px-5 pb-5">
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={d.enabled} disabled={save.isPending} onChange={(e) => send(e.target.checked, rows)} />
          {tr('Adresser un arbitrage à une instance')}
        </label>
        {d.enabled && (
          <>
            <ul className="m-0 flex list-none flex-col gap-2 p-0">
              {rows.map((r, i) => (
                <li key={r.id ?? `new-${i}`} className="flex flex-wrap items-center gap-2">
                  <Input aria-label={tr('Nom de l’instance')} className="min-w-0 flex-[1_1_14rem]" maxLength={120} value={r.name} onChange={(e) => setDraft(rows.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} />
                  <label className="flex items-center gap-1.5">
                    <input type="checkbox" aria-label={tr('Instance active : {name}', { name: r.name })} checked={r.active} onChange={(e) => setDraft(rows.map((x, j) => (j === i ? { ...x, active: e.target.checked } : x)))} />
                    {tr('Active')}
                  </label>
                </li>
              ))}
            </ul>
            <form
              className="flex flex-wrap items-end gap-2"
              onSubmit={(e) => {
                e.preventDefault()
                if (name.trim()) {
                  setDraft([...rows, { name: name.trim(), active: true }])
                  setName('')
                }
              }}
            >
              <Input aria-label={tr('Nouvelle instance')} placeholder={d.suggestions.length ? tr('Par exemple : {names}', { names: d.suggestions.map((s) => tr(s)).join(', ') }) : tr('Par exemple : Bureau municipal, Comité de direction')} className="min-w-0 flex-[1_1_16rem]" maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />
              <Button size="sm" type="submit" variant="secondary" disabled={!name.trim()}>
                {tr('Ajouter')}
              </Button>
            </form>
            {/* Instances proposées selon le secteur (0.8.2) : comité de direction, d'investissement… */}
            {(() => {
              const taken = new Set(rows.map((r) => r.name.trim().toLocaleLowerCase()))
              const left = d.suggestions.map((s) => tr(s)).filter((s) => !taken.has(s.toLocaleLowerCase()))
              return left.length > 0 && (
                <p className="m-0 flex flex-wrap items-center gap-2 text-muted">
                  {tr('Proposées :')}
                  {left.map((s) => (
                    <Button key={s} size="sm" variant="ghost" onClick={() => setDraft([...rows, { name: s, active: true }])}>
                      {tr('+ {name}', { name: s })}
                    </Button>
                  ))}
                </p>
              )
            })()}
            {draft && (
              <span>
                <Button variant="primary" disabled={save.isPending} onClick={() => send(d.enabled, rows)}>
                  {tr('Enregistrer les instances')}
                </Button>
              </span>
            )}
          </>
        )}
      </div>
    </Card>
  )
}
