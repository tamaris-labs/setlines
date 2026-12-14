/**
 * Imports en nombre (0.1.10) : une liste de personnes (E22) ou un portefeuille existant (E23),
 * depuis un fichier Excel ou CSV. Deux temps : « Essayer » dit ligne par ligne ce qui serait fait
 * sans rien écrire, puis « Importer ».
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'

import { api, type BulkImportOut, type PeopleImportUndo } from '../api'
import { Badge } from './ui/Badge'
import { Button } from './ui/Button'
import { Dialog, DialogContent } from './ui/Dialog'
import { Select } from './ui/Field'
import { toast } from './ui/toast'
import { lang, tr } from '../lib/i18n'

type Kind = 'people' | 'projects'

const TEXT: Record<Kind, { title: string; help: string; example: string }> = {
  people: {
    title: tr('Importer une liste de personnes'),
    help: tr('Un export de l’annuaire, en Excel ou CSV : Nom, Courriel, et si vous voulez Fonction, Rôle (lecteur, contributeur, responsable, pilote) et Équipe. Aucun courriel n’est envoyé aux nouveaux comptes : chacun demande son lien de connexion avec son adresse. Une personne qui a déjà un compte dans une autre organisation est prévenue.'),
    example: '/api/import/people/example.csv',
  },
  projects: {
    title: tr('Importer une liste de projets'),
    help: tr('Votre portefeuille existant, en Excel ou CSV : Projet, Portefeuille ou Direction, et si vous voulez Chef de projet, Début, Fin, Budget prévu, Engagé, Consommé, Avancement, Statut, Météo, Objectif. Les projets sont créés en suivi global, sans planning.'),
    example: '/api/import/projects/example.csv',
  },
}

const TONE = { created: 'calm', updated: 'swell', kept: 'neutral', error: 'rough' } as const

type Outcome = keyof typeof TONE

/** Une ligne du rapport : « À créer » pendant l'essai, « Créé » une fois l'import fait. */
export function outcomeLabel(outcome: Outcome, applied: boolean, kind: Kind): string {
  if (outcome === 'kept') return tr('Déjà là')
  if (outcome === 'error') return tr('Refusée')
  if (outcome === 'updated') return applied ? tr('Mise à jour') : tr('À mettre à jour')
  if (kind === 'people') return applied ? tr('Ajoutée') : tr('À ajouter')
  return applied ? tr('Créé') : tr('À créer')
}

/** Message de fin, accordé au nombre (« 1 projet créé », « 2 projets créés »). */
export function importDone(kind: Kind, n: number): string {
  if (kind === 'people') return tr(n > 1 ? '{n} personnes ajoutées' : '{n} personne ajoutée', { n })
  return tr(n > 1 ? '{n} projets créés' : '{n} projet créé', { n })
}

function toCreate(kind: Kind, n: number): string {
  if (kind === 'people') return tr(n > 1 ? '{n} personnes à ajouter' : '{n} personne à ajouter', { n })
  return tr(n > 1 ? '{n} projets à créer' : '{n} projet à créer', { n })
}

export function importSummary(kind: Kind, report: BulkImportOut): string {
  const vars = {
    created: report.applied ? importDone(kind, report.created) : toCreate(kind, report.created),
    kept: tr('{n} déjà là', { n: report.kept }),
    errors: tr(report.errors > 1 ? '{n} lignes refusées' : '{n} ligne refusée', { n: report.errors }),
  }
  if (report.updated) {
    const updated = report.applied
      ? tr(report.updated > 1 ? '{n} mises à jour' : '{n} mise à jour', { n: report.updated })
      : tr(report.updated > 1 ? '{n} à mettre à jour' : '{n} à mettre à jour', { n: report.updated })
    vars.created = `${vars.created}, ${updated}`
  }
  return report.applied ? tr('Import fait : {created}, {kept}, {errors}.', vars) : tr('Essai : {created}, {kept}, {errors}. Rien n’est encore écrit.', vars)
}

/** Lignes que l’import écrirait : créations et mises à jour. */
export function pending(report: BulkImportOut): number {
  return report.created + (report.updated ?? 0)
}

export function importButtonLabel(n: number): string {
  return tr(n > 1 ? 'Importer {n} lignes' : 'Importer {n} ligne', { n })
}

export function BulkImportDialog({ kind, open, onOpenChange }: { kind: Kind; open: boolean; onOpenChange: (open: boolean) => void }) {
  const qc = useQueryClient()
  const [file, setFile] = useState<File | null>(null)
  const [report, setReport] = useState<BulkImportOut | null>(null)
  const text = TEXT[kind]
  const fileInput = useRef<HTMLInputElement>(null)
  // Rôle et équipe valant pour toute ligne du fichier qui n’a pas les siens (personnes seulement)
  const [defaultRole, setDefaultRole] = useState('')
  const [defaultTeam, setDefaultTeam] = useState('')
  // Personnes déjà là : rôle, fonction et équipe mis à jour (0.2.6)
  const [update, setUpdate] = useState(false)
  // Annulation de l’import fait : un second appui confirme
  const [undoArmed, setUndoArmed] = useState(false)
  const [undone, setUndone] = useState<PeopleImportUndo | null>(null)
  const teams = useQuery({ queryKey: ['teams'], queryFn: api.teams.list, enabled: open && kind === 'people' })
  const run = useMutation({
    mutationFn: (apply: boolean) => api.bulkImport(kind, file!, apply, { role: defaultRole, team: defaultTeam, update }),
    onSuccess: (out) => {
      setReport(out)
      if (out.applied) {
        toast.success(importDone(kind, out.created))
        setUndoArmed(false)
        setUndone(null)
        qc.invalidateQueries({ queryKey: kind === 'people' ? ['admin'] : ['projects'] })
      }
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const undo = useMutation({
    mutationFn: (id: string) => api.peopleImport.undo(id),
    onSuccess: (out) => {
      setUndone(out)
      setUndoArmed(false)
      toast.success(tr('Import annulé'))
      qc.invalidateQueries({ queryKey: ['admin'] })
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const close = (next: boolean) => {
    if (!next) {
      setFile(null)
      setReport(null)
      setUndone(null)
      setUndoArmed(false)
    }
    onOpenChange(next)
  }
  return (
    <Dialog open={open} onOpenChange={close}>
      <DialogContent title={text.title} description={text.help}>
        <div className="flex flex-col gap-3">
          <a href={`${text.example}?lang=${lang() === 'en' ? 'en' : 'fr'}`} download className="self-start text-accent">
            {tr('Télécharger le modèle (CSV)')}
          </a>
          <a href="#/aide?article=import-listes" className="self-start text-accent">
            {tr('Aide : importer des personnes et des projets')}
          </a>
          {/* Le champ natif parle la langue du navigateur : un bouton à nous, le nom du fichier à côté */}
          <input
            ref={fileInput}
            type="file"
            className="sr-only"
            tabIndex={-1}
            aria-label={tr('Fichier à importer')}
            accept=".xlsx,.csv,.txt"
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null)
              setReport(null)
            }}
          />
          <span className="flex min-w-0 flex-wrap items-center gap-2">
            <Button variant="secondary" onClick={() => fileInput.current?.click()}>
              {file ? tr('Changer de fichier') : tr('Choisir un fichier')}
            </Button>
            <span className="min-w-0 break-all text-muted">{file ? file.name : tr('Aucun fichier choisi')}</span>
          </span>
          {kind === 'people' && (
            <div className="grid gap-2 sm:grid-cols-2">
              <label className="flex min-w-0 flex-col gap-1">
                <span className="text-muted">{tr('Rôle par défaut')}</span>
                <Select value={defaultRole} onChange={(e) => { setDefaultRole(e.target.value); setReport(null) }}>
                  <option value="">{tr('Celui du fichier, sinon lecteur')}</option>
                  <option value="lecteur">{tr('Lecteur')}</option>
                  <option value="contributeur">{tr('Contributeur')}</option>
                  <option value="responsable">{tr('Responsable')}</option>
                  <option value="pilote">{tr('Pilote')}</option>
                </Select>
              </label>
              <label className="flex min-w-0 flex-col gap-1">
                <span className="text-muted">{tr('Équipe par défaut')}</span>
                <Select value={defaultTeam} onChange={(e) => { setDefaultTeam(e.target.value); setReport(null) }}>
                  <option value="">{tr('Celle du fichier, sinon aucune')}</option>
                  {teams.data?.map((t) => (
                    <option key={t.id} value={t.name}>{t.name}</option>
                  ))}
                </Select>
              </label>
              <p className="m-0 text-muted sm:col-span-2">{tr('Valables pour les lignes du fichier qui n’ont pas leur propre rôle ou équipe. Le rôle vaut sur toute l’organisation.')}</p>
              <label className="flex min-h-[var(--sl-target-min)] items-start gap-2 sm:col-span-2">
                <input type="checkbox" className="mt-1" checked={update} onChange={(e) => { setUpdate(e.target.checked); setReport(null) }} />
                <span>{tr('Mettre à jour les personnes déjà là : rôle sur l’organisation, fonction, équipe ajoutée. Le rôle d’un administrateur ne change pas.')}</span>
              </label>
            </div>
          )}
          {report?.columns && (
            <div className="flex flex-col gap-1">
              <p className="m-0 font-medium">{tr('Colonnes reconnues')}</p>
              <ul className="m-0 grid list-none gap-x-4 gap-y-0.5 p-0 sm:grid-cols-2">
                {report.columns.map((c) => (
                  <li key={c.field} className="flex min-w-0 flex-wrap gap-x-1">
                    <span className="font-medium">{c.field}</span>
                    <span className={c.header ? 'text-muted' : c.required ? 'text-rough' : 'text-muted'}>
                      {c.header ? tr('← « {header} »', { header: c.header }) : c.required ? tr('colonne introuvable') : tr('absente')}
                    </span>
                  </li>
                ))}
              </ul>
              {report.ignored && report.ignored.length > 0 && (
                <p className="m-0 text-muted">{tr('Colonnes ignorées : {list}', { list: report.ignored.join(', ') })}</p>
              )}
            </div>
          )}
          {report && (
            <div className="flex flex-col gap-2">
              <p className="m-0 font-medium">
                {importSummary(kind, report)}
              </p>
              <ul className="m-0 flex max-h-72 list-none flex-col gap-1 overflow-y-auto p-0">
                {report.lines.map((l) => (
                  <li key={`${l.row}-${l.name}`} className="flex flex-wrap items-center gap-2">
                    <span className="font-data text-muted">{tr('ligne {n}', { n: l.row })}</span>
                    <Badge tone={TONE[l.outcome]}>{outcomeLabel(l.outcome, report.applied, kind)}</Badge>
                    <span className="font-medium">{l.name}</span>
                    {l.message && <span className="text-muted">{l.message}</span>}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {undone && (
            <div className="flex flex-col gap-1">
              <p className="m-0 font-medium">{tr('Import annulé')}</p>
              <ul className="m-0 flex list-none flex-col gap-0.5 p-0 text-muted">
                {undone.lines.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </div>
          )}
          {/* Au téléphone, les boutons restent au bas de la fenêtre, sans défilement pour les
              atteindre, et prennent toute la largeur (0.2.6) */}
          <span className="sticky -bottom-5 -mx-5 -mb-5 flex flex-wrap gap-2 border-t border-line bg-surface px-5 py-3 max-sm:flex-col max-sm:items-stretch">
            {report?.applied && report.import_id && !undone ? (
              <Button variant="secondary" disabled={undo.isPending} onClick={() => (undoArmed ? undo.mutate(report.import_id!) : setUndoArmed(true))}>
                {undoArmed ? tr('Confirmer : annuler cet import') : tr('Annuler cet import')}
              </Button>
            ) : (
              <Button variant="secondary" disabled={!file || run.isPending} onClick={() => run.mutate(false)}>
                {tr('Essayer')}
              </Button>
            )}
            <Button disabled={!file || run.isPending || !report || report.applied || pending(report) === 0} onClick={() => run.mutate(true)}>
              {report && !report.applied && pending(report) ? importButtonLabel(pending(report)) : tr('Importer')}
            </Button>
          </span>
        </div>
      </DialogContent>
    </Dialog>
  )
}
