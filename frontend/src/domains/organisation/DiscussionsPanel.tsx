import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type FormEvent } from 'react'

import { api, type DiscussionMode, type DiscussionTool } from '../../api'
import { templateExample, templateProblem, toolLabel } from '../../lib/exchanges'
import { useMe } from '../../lib/session'
import { cn } from '../../lib/cn'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { Input, Select } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

/**
 * Réglage « Discussions » de l'organisation (lot DK) : les fils d'échanges internes seuls, ou un
 * outil délégué (Teams, Slack, Mattermost, autre) que le bouton « Discuter » ouvre. Les fils
 * internes restent disponibles dans les deux cas ; seuls le titre et le lien d'un élément sortent.
 */
export function DiscussionsPanel() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['discussions'], queryFn: api.discussions.get })
  const demo = Boolean(useMe().data?.demo_organisation)
  const [mode, setMode] = useState<DiscussionMode>('internal')
  const [tool, setTool] = useState<DiscussionTool>('teams')
  const [template, setTemplate] = useState('')
  useEffect(() => {
    if (!q.data) return
    setMode(q.data.mode)
    setTool(q.data.tool ?? 'teams')
    setTemplate(q.data.template ?? '')
  }, [q.data])
  const save = useMutation({
    mutationFn: () => api.discussions.set({ mode, tool: mode === 'delegated' ? tool : null, template: template.trim() || null }),
    onSuccess: (d) => {
      qc.setQueryData(['discussions'], d)
      qc.invalidateQueries({ queryKey: ['me'], exact: true })
      toast.success(d.mode === 'delegated' ? tr('Discussions déléguées à {toolLabel}', { toolLabel: toolLabel[d.tool!] }) : tr('Discussions internes'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (!q.data) return null
  const needsTemplate = mode === 'delegated' && tool !== 'teams'
  const problem = needsTemplate ? templateProblem(template) : null
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!problem) save.mutate()
  }
  const choice = (value: DiscussionMode, title: string, hint: string) => (
    <label className={cn('flex cursor-pointer gap-3 rounded-ui border p-4', mode === value ? 'border-accent bg-accent-soft' : 'border-line bg-surface hover:bg-sunken')}>
      <input type="radio" name="discussion-mode" value={value} checked={mode === value} disabled={demo} onChange={() => setMode(value)} />
      <span className="flex flex-col gap-1">
        <span className="font-semibold">{title}</span>
        <span className="text-[length:var(--sl-text-small)] text-muted">{hint}</span>
      </span>
    </label>
  )
  return (
    <Card>
      <CardHeader title={tr('Discussions')} subtitle={tr('Où l’on discute d’un projet, d’une tâche ou avec une personne. Les fils d’échanges restent toujours disponibles.')} />
      {demo && (
        <p className="m-0 mx-5 mb-4 rounded-ui-sm bg-sunken px-3 py-2 text-muted">{tr('Démonstration partagée : ce réglage changerait l’écran de tous les visiteurs ; il ne se modifie pas ici.')}</p>
      )}
      <form onSubmit={submit} className="flex flex-col gap-4 px-5 pb-5">
        <div className="grid gap-3 lg:grid-cols-2">
          {choice('internal', tr('Fils d’échanges'), tr('Les échanges sur chaque projet, tâche, séance et demande, rassemblés dans « Mes échanges ».'))}
          {choice('delegated', tr('Outil de l’organisation'), tr('En plus des fils, un bouton « Discuter » ouvre Teams ou votre outil de discussion.'))}
        </div>
        {mode === 'delegated' && (
          <div className="flex flex-col gap-3">
            <label className="flex flex-col gap-1.5">
              <span className="font-medium">{tr('Outil')}</span>
              <Select value={tool} disabled={demo} onChange={(e) => setTool(e.target.value as DiscussionTool)} className="w-auto max-w-full">
                {(Object.keys(toolLabel) as DiscussionTool[]).map((t) => (
                  <option key={t} value={t}>
                    {toolLabel[t]}
                  </option>
                ))}
              </Select>
            </label>
            {tool === 'teams' ? (
              <p className="m-0 text-muted">{tr('« Discuter » ouvre une conversation Teams avec les personnes concernées, nommée d’après l’élément, avec son lien. Aucune application à enregistrer.')}</p>
            ) : (
              <label className="flex flex-col gap-1.5">
                <span className="font-medium">{tr('Modèle de lien')}</span>
                <Input
                  value={template}
                  disabled={demo}
                  autoComplete="off"
                  spellCheck={false}
                  placeholder={templateExample[tool]}
                  aria-invalid={Boolean(template && problem)}
                  aria-describedby="discussion-template-hint"
                  onChange={(e) => setTemplate(e.target.value)}
                />
                <span id="discussion-template-hint" className={cn('text-[length:var(--sl-text-small)]', template && problem ? 'text-rough' : 'text-muted')}>
                  {template && problem ? problem : tr('Une adresse https://. Variables : {emails} (adresses des personnes), {topic} (titre), {url} (lien Setlines).')}
                </span>
              </label>
            )}
            <p className="m-0 rounded-ui-sm bg-sunken px-3 py-2 text-[length:var(--sl-text-small)] text-muted">{tr('Seuls partent le titre de l’élément, son lien et les adresses des personnes qui peuvent le lire : jamais de contenu, de montant ni de risque. Pas de « Discuter » sur un projet confidentiel pour qui n’en est pas membre ; un prestataire ne l’a que sur ses tâches.')}</p>
          </div>
        )}
        <div>
          <Button type="submit" variant="primary" disabled={demo || save.isPending || Boolean(problem)}>{tr('Enregistrer les discussions')}</Button>
        </div>
      </form>
    </Card>
  )
}
