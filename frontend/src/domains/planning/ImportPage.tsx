import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState, type DragEvent } from 'react'

import { api, type ImportField, type ImportPreview, type ImportResult, type Project } from '../../api'
import { Badge } from '../../components/ui/Badge'
import { Button, linkButton } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { Field, Input, Select } from '../../components/ui/Field'
import { Segmented } from '../../components/ui/Tabs'
import { toast } from '../../components/ui/toast'
import { cn } from '../../lib/cn'
import { hashParam, planPath, projectPath } from '../../lib/router'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { tr } from '../../lib/i18n'
import { dryKey, sourceNotice } from '../../lib/importSource'

type Mapping = ImportPreview['mapping']

function flat(list: Project[]): Project[] {
  return list.flatMap((p) => [p, ...flat(p.children)])
}

/** Étape 1 : déposer un fichier, ou télécharger le fichier exemple. */
function Drop({ onFile, busy }: { onFile: (f: File) => void; busy: boolean }) {
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const drop = (e: DragEvent) => {
    e.preventDefault()
    setOver(false)
    const file = e.dataTransfer.files[0]
    if (file) onFile(file)
  }
  return (
    <div className="flex flex-col gap-3">
      <div
        role="button"
        tabIndex={0}
        onClick={() => input.current?.click()}
        onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
        className={cn(
          'flex min-h-56 cursor-pointer flex-col items-center justify-center gap-2 rounded-ui border-2 border-dashed p-8 text-center transition-colors',
          over ? 'border-accent bg-accent/5' : 'border-line-strong hover:border-accent',
        )}
      >
        <span className="text-[length:var(--sl-panel-title)] font-semibold">{busy ? tr('Lecture du fichier…') : tr('Glissez un fichier Excel, CSV ou MS Project ici')}</span>
        <span className="text-muted">{tr('ou cliquez pour le choisir · .xlsx, .csv ou .xml (MS Project), 5 Mo au plus')}</span>
        <input
          ref={input}
          type="file"
          accept=".xlsx,.xlsm,.csv,.txt,.xml,.mpp"
          className="sr-only"
          aria-label={tr('Fichier à importer')}
          onChange={(e) => e.target.files?.[0] && onFile(e.target.files[0])}
        />
      </div>
      <p className="m-0 text-muted">{tr('Seuls le nom et une date sont obligatoires : durées, niveaux, avancement, liens et jalons sont déduits s\'ils manquent.')}{' '}<a href={api.imports.exampleUrl} className="text-accent underline" download>{tr('Télécharger le fichier exemple')}</a>{' '}{tr('(30 lignes, phases, liens et jalons).')}</p>
      <p className="m-0 text-muted">{tr('MS Project : ouvrez le planning, puis Fichier › Enregistrer sous › Format XML, et déposez le fichier .xml. Phases, tâches, jalons, liens, avancement et ressources sont repris ; les liens début-début ou fin-fin deviennent des liens fin-début qui gardent les dates.')}</p>
      <p className="m-0 text-muted">{tr('Jira, Redmine, OpenProject : déposez l\'export CSV tel quel, l\'outil est reconnu à ses colonnes ; les parents deviennent des phases, le statut donne l\'avancement.')}</p>
    </div>
  )
}

/** Étape 2 : aperçu, correspondance des colonnes et projet de destination. */
function Mapper({
  file,
  preview,
  onDone,
  onCancel,
}: {
  file: File
  preview: ImportPreview
  onDone: (r: ImportResult) => void
  onCancel: () => void
}) {
  const qc = useQueryClient()
  const options = useQuery({ queryKey: ['create-options'], queryFn: api.create.options })
  const projects = useQuery({ queryKey: ['projects'], queryFn: api.projects })
  const [mapping, setMapping] = useState<Mapping>(preview.mapping)
  const preset = hashParam('projet')
  const [mode, setMode] = useState<'new' | 'existing'>(preset ? 'existing' : 'new')
  // Un planning MS Project porte son titre : il nomme le projet mieux que le fichier (audit du 12 novembre)
  const xmlTitle = preview.filename.toLowerCase().endsWith('.xml') ? preview.sheet?.trim() : ''
  const [name, setName] = useState(xmlTitle || preview.filename.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' '))
  const [portfolio, setPortfolio] = useState('')
  const [target, setTarget] = useState(preset ?? '')

  const empty = flat(projects.data ?? []).filter((p) => p.access.can_edit && !p.has_plan && !p.masked && !p.children.length)
  const portfolios = options.data?.portfolios ?? []
  const portfolioId = portfolio || portfolios[0]?.id || ''
  const fieldOf = (col: number) => (Object.entries(mapping).find(([, c]) => c === col)?.[0] ?? '') as ImportField | ''
  const assign = (col: number, field: ImportField | '') =>
    setMapping((m) => {
      const next: Mapping = {}
      for (const [k, c] of Object.entries(m) as [ImportField, number][]) if (c !== col && k !== field) next[k] = c
      if (field) next[field] = col
      return next
    })
  const missing = [
    mapping.name === undefined && tr('la colonne du nom'),
    mapping.start === undefined && mapping.end === undefined && tr('une colonne de date (début ou fin)'),
  ].filter(Boolean)

  const where = mode === 'existing' ? { project_id: target } : { project: { name: name.trim(), portfolio_id: portfolioId } }
  // Le rapport à blanc ne vaut que pour la correspondance et la destination qui l'ont produit
  const key = dryKey(file, mapping, where)
  const [dry, setDry] = useState<{ key: string; report: ImportResult } | null>(null)
  const checked = dry?.key === key ? dry.report : null
  const check = useMutation({
    mutationFn: () => api.imports.run(file, mapping, where, true),
    onSuccess: (report) => setDry({ key, report }),
    onError: (e: Error) => toast.error(e.message),
  })
  const run = useMutation({
    mutationFn: () => api.imports.run(file, mapping, where),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ['projects'] })
      qc.invalidateQueries({ queryKey: ['summary'] })
      qc.removeQueries({ queryKey: ['plan', r.project_id] })
      qc.removeQueries({ queryKey: ['project', r.project_id] })
      onDone(r)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const ready =
    missing.length === 0 && (mode === 'existing' ? Boolean(target) : name.trim().length >= 2 && Boolean(portfolioId))

  return (
    <div className="flex flex-col gap-5">
      <Card className="overflow-hidden">
        <CardHeader
          title={preview.filename}
          actions={sourceNotice(preview.source) ? <Badge tone="accent">{sourceNotice(preview.source)}</Badge> : undefined}
          subtitle={tr('{row_count} ligne{v}{v2} · aperçu des 10 premières · vérifiez la correspondance de chaque colonne', { row_count: preview.row_count, v: preview.row_count > 1 ? 's' : '', v2: preview.sheet ? ` · ${preview.filename.toLowerCase().endsWith('.xml') ? 'planning' : 'feuille'} « ${preview.sheet} »` : '' })}
        />
        <div role="region" tabIndex={0} aria-label={tr('Aperçu du fichier, défilant')} className="overflow-x-auto">
          <table className="sl-table w-full border-collapse text-[length:var(--sl-text-small)]">
            <caption className="sr-only">{tr('Aperçu du fichier')}</caption>
            <thead>
              <tr>
                {preview.headers.map((h, i) => (
                  <th key={i} className="min-w-44 border-t border-line px-3 py-2 text-left align-bottom font-normal">
                    <div className="flex flex-col gap-1.5">
                      <span className="truncate font-semibold text-ink" title={h}>
                        {h || tr('Colonne {v}', { v: i + 1 })}
                      </span>
                      <Select
                        aria-label={tr('Correspondance de la colonne {v}', { v: h || i + 1 })}
                        value={fieldOf(i)}
                        onChange={(e) => assign(i, e.target.value as ImportField | '')}
                        className={cn('h-[calc(var(--sl-control-h)-6px)] text-[length:var(--sl-text-small)]', fieldOf(i) ? 'border-accent text-accent' : 'text-muted')}
                      >
                        <option value="">{tr('Ignorer')}</option>
                        {preview.fields.map((f) => (
                          <option key={f.key} value={f.key}>
                            {f.label}
                            {f.required ? ' *' : ''}
                          </option>
                        ))}
                      </Select>
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {preview.rows.map((row, r) => (
                <tr key={r} className="border-t border-line">
                  {preview.headers.map((_, c) => (
                    <td key={c} className={cn('max-w-64 truncate px-3 py-1.5', !fieldOf(c) && 'text-hint')}>
                      {row[c]}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card className="flex flex-col gap-4 p-5">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Destination')}</h2>
        <Segmented
          label={tr('Destination')}
          value={mode}
          options={[
            ['new', tr('Nouveau projet')],
            ['existing', tr('Projet sans planning')],
          ]}
          onChange={setMode}
        />
        {mode === 'new' ? (
          portfolios.length ? (
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label={tr('Nom du projet')}>{(id) => <Input id={id} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
              <Field label={tr('Portefeuille')}>
                {(id) => (
                  <Select id={id} value={portfolioId} onChange={(e) => setPortfolio(e.target.value)}>
                    {portfolios.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.org_unit ? `${p.org_unit.name} · ` : ''}
                        {p.name}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
            </div>
          ) : (
            <p className="m-0 text-muted">{tr('Vos droits ne permettent pas de créer un projet : importez dans un projet existant.')}</p>
          )
        ) : empty.length ? (
          <Field label={tr('Projet')} hint={tr('Seuls les projets que vous gérez et qui n\'ont pas encore de planning détaillé')}>
            {(id, hint) => (
              <Select id={id} aria-describedby={hint} value={target} onChange={(e) => setTarget(e.target.value)}>
                <option value="">{tr('Choisir…')}</option>
                {empty.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </Select>
            )}
          </Field>
        ) : (
          <p className="m-0 text-muted">{tr('Aucun projet sans planning parmi ceux que vous gérez.')}</p>
        )}
        {missing.length > 0 && <p className="m-0 text-rough">{tr('Indiquez {join}.', { join: missing.join(' et ') })}</p>}
        {checked && <DryReport result={checked} />}
        <div className="flex flex-wrap gap-2">
          {checked ? (
            <Button variant="primary" disabled={!ready || run.isPending} onClick={() => run.mutate()}>
              {run.isPending ? tr('Import en cours…') : tr('Importer {row_count} ligne{v}', { row_count: preview.row_count, v: preview.row_count > 1 ? 's' : '' })}
            </Button>
          ) : (
            <Button variant="primary" disabled={!ready || check.isPending} onClick={() => check.mutate()}>
              {check.isPending ? tr('Contrôle en cours…') : tr('Contrôler avant d\'importer')}
            </Button>
          )}
          <Button variant="ghost" onClick={onCancel}>{tr('Choisir un autre fichier')}</Button>
        </div>
      </Card>
    </div>
  )
}

function Figures({ result }: { result: ImportResult }) {
  const tasks = result.imported - result.milestones
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {[
        [tr('Phases'), result.phases],
        [tr('Tâches'), tasks],
        [tr('Jalons'), result.milestones],
        [tr('Lignes rejetées'), result.rejected.length],
      ].map(([label, value]) => (
        <div key={label} className="flex flex-col rounded-ui-sm bg-sunken/60 p-3">
          <span className="text-muted">{label}</span>
          <span className={cn('font-data text-[length:var(--sl-page-title)]', label === 'Lignes rejetées' && Number(value) > 0 && 'text-rough')}>{value}</span>
        </div>
      ))}
    </div>
  )
}

function Notes({ result }: { result: ImportResult }) {
  return (
    <>
      {result.rejected.length > 0 && (
        <Card className="overflow-hidden">
          <CardHeader title={tr('Lignes rejetées')} subtitle={tr('Corrigez-les dans le fichier, ou ajoutez-les ensuite dans le Gantt')} />
          {result.rejected.map((r, i) => (
            <p key={i} className="m-0 border-t border-line px-5 py-2">
              <span className="font-data text-muted">{tr('Ligne {row}', { row: r.row })}</span> · {r.reason}
            </p>
          ))}
        </Card>
      )}
      {result.corrected.length > 0 && (
        <Card className="overflow-hidden">
          <CardHeader title={tr('Corrections ({length})', { length: result.corrected.length })} subtitle={tr('Ce que Setlines a déduit ou ajusté')} />
          {result.corrected.map((c, i) => (
            <p key={i} className="m-0 border-t border-line px-5 py-2">
              <span className="font-data text-muted">{tr('Ligne {row}', { row: c.row })}</span> · {c.note}
            </p>
          ))}
        </Card>
      )}
    </>
  )
}

/** Rapport à blanc : ce que l'import ferait, avant de rien écrire. */
function DryReport({ result }: { result: ImportResult }) {
  return (
    <div className="flex flex-col gap-3 rounded-ui border border-line p-4">
      <h3 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Rapport à blanc : rien n\'est encore écrit')}</h3>
      <Figures result={result} />
      <Notes result={result} />
    </div>
  )
}

/** Étape 3 : rapport d'import. */
function Report({ result, onAgain }: { result: ImportResult; onAgain: () => void }) {
  return (
    <div className="flex flex-col gap-5">
      <Card className="flex flex-col gap-4 p-5">
        <div className="flex flex-wrap items-baseline gap-2">
          <h2 className="m-0 text-[length:var(--sl-card-title)] font-display-style">{tr('« {project_name} » est importé', { project_name: result.project_name })}</h2>
          {result.created && <Badge tone="accent">{tr('Nouveau projet')}</Badge>}
        </div>
        <Figures result={result} />
        <div className="flex flex-wrap gap-2">
          {result.project_id && <a href={planPath(result.project_id)} className={linkButton('primary')}>{tr('Ouvrir le planning')}</a>}
          {result.project_id && <a href={projectPath(result.project_id)} className={linkButton('secondary')}>{tr('Ouvrir la fiche')}</a>}
          <Button variant="ghost" onClick={onAgain}>{tr('Importer un autre fichier')}</Button>
        </div>
      </Card>
      <Notes result={result} />
    </div>
  )
}

/** Importer un planning depuis Excel, CSV ou MS Project (parcours P3). */
export function ImportPage() {
  const [file, setFile] = useState<File | null>(null)
  const [result, setResult] = useState<ImportResult | null>(null)
  const preview = useMutation({
    mutationFn: (f: File) => api.imports.preview(f),
    onError: (e: Error) => {
      toast.error(e.message)
      setFile(null)
    },
  })
  const reset = () => {
    setFile(null)
    setResult(null)
    preview.reset()
  }

  return (
    <div className="flex flex-col gap-6">
      <ScreenHeader
        title={tr('Importer un planning')}
        note={tr('Depuis Excel, un export de MS Project ou un fichier CSV : la correspondance des colonnes est proposée, vous la vérifiez, Setlines construit phases, tâches, jalons et liens.')}
      />
      {result ? (
        <Report result={result} onAgain={reset} />
      ) : file && preview.data ? (
        <Mapper file={file} preview={preview.data} onDone={setResult} onCancel={reset} />
      ) : (
        <Drop
          busy={preview.isPending}
          onFile={(f) => {
            setFile(f)
            preview.mutate(f)
          }}
        />
      )}
    </div>
  )
}
