import { useQuery } from '@tanstack/react-query'
import { Command } from 'cmdk'
import { useEffect, useRef, useState } from 'react'

import { api, type SearchResults } from '../api'

import { usePreferences } from '../lib/preferences'
import { fullLabel, palettePages } from '../lib/nav'
import { currentProjectId, designSystemShown, meetingPath, navigate, planPath, projectPath, trashPath } from '../lib/router'
import { useMe } from '../lib/session'
import { useHidden } from '../lib/modules'
import { tr } from '../lib/i18n'
import { matchProjects } from '../lib/projectSearch'
import { parseCode } from '../lib/codes'
import { useCanQuickCreate } from '../lib/quickCreate'
import { FOLDED_SETTINGS, SETTING_TABS, settingHref, tabHref } from '../lib/setupSettings'
import { CodedName, CodeMark } from './ui/CodeMark'
import { openDocument } from '../lib/openDocument'

const group = 'px-2 pt-3 pb-1 text-[length:var(--sl-text-min)] text-muted [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:pb-1'
const item =
  'flex cursor-pointer items-center justify-between rounded-ui-sm px-3 py-2 data-[selected=true]:bg-sunken text-ink'
// Résultat d'un objet (1.2.0, codes courts) : au téléphone, son projet passe sur une seconde ligne
const objectItem = `${item} max-sm:flex-col max-sm:items-start max-sm:gap-0.5`
const objectProject = 'shrink-0 truncate pl-3 text-[length:var(--sl-text-min)] text-muted max-sm:max-w-full max-sm:pl-0'

/** Palette de commandes (Ctrl+K) : aller partout et agir sans souris. */
export function CommandPalette({
  open,
  onOpenChange,
  onFeedback,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  onFeedback: () => void
}) {
  const prefs = usePreferences()
  const me = useMe().data
  const canCreate = useCanQuickCreate(open && Boolean(me?.is_member))
  // Toutes les pages autorisées, menu ou non (P7) : lib/nav, testé par taille (P11)
  const hidden = useHidden(me)
  const pages = me ? palettePages(me, hidden, designSystemShown) : []
  // Depuis un projet : sa corbeille, rangée sous Gouvernance, pour qui peut la voir (lot DD)
  const projectId = open ? currentProjectId() : null
  const project = useQuery({ queryKey: ['project', projectId], queryFn: () => api.project.get(projectId!), enabled: !!projectId, staleTime: 30_000 })
  const here = projectId && project.data?.access.can_edit && !project.data.access.vendor_view ? project.data : null
  // Recherche dans les échanges et documents des projets visibles (après une courte pause)
  const [text, setText] = useState('')
  const [q, setQ] = useState('')
  useEffect(() => {
    const t = window.setTimeout(() => setQ(text.trim()), 250)
    return () => window.clearTimeout(t)
  }, [text])
  useEffect(() => {
    if (!open) setText('')
  }, [open])
  const found = useQuery({ queryKey: ['search', q], queryFn: () => api.search(q), enabled: open && !!me && q.length >= 2, staleTime: 30_000 })
  // Un code lisible tapé (« P-12 », 0.8.4) : l'objet seul, cherché sous les droits de la personne
  const isCode = parseCode(q) !== null
  const coded = useQuery({ queryKey: ['codes', q], queryFn: () => api.codes(q), enabled: open && !!me && isCode, staleTime: 30_000 })
  const codeHit = isCode && q === text.trim() && coded.data?.length === 1 ? coded.data[0] : null
  // Les projets que la personne peut lire, par leur nom (la liste du menu Projets, déjà filtrée par ses droits)
  const all = useQuery({ queryKey: ['projects'], queryFn: api.projects, enabled: open && !!me, staleTime: 30_000 })
  const projectHits = matchProjects(all.data ?? [], text)
  const results: SearchResults = (q === text.trim() && found.data) || { messages: [], files: [], tasks: [] }
  const openMessage = (m: SearchResults['messages'][number]) => {
    window.location.hash =
      m.target_type === 'meeting' ? meetingPath(m.target_id) : m.target_type === 'request' ? `#/demandes/${m.target_id}` : `${projectPath(m.project_id)}?onglet=echanges`
  }
  // Échap ou fermeture : le focus revient à ce qui l'avait avant l'ouverture (audit U07). Relevé
  // au rendu qui ouvre, avant que la boîte de dialogue ne prenne le focus.
  const opener = useRef<HTMLElement | null>(null)
  const wasOpen = useRef(false)
  if (open && !wasOpen.current) {
    const active = document.activeElement
    opener.current = active instanceof HTMLElement && active !== document.body ? active : null
  }
  wasOpen.current = open
  useEffect(() => {
    if (open || !opener.current) return
    const el = opener.current
    opener.current = null
    const t = window.setTimeout(() => {
      const now = document.activeElement
      if ((!now || now === document.body) && el.isConnected) el.focus()
    }, 0)
    return () => window.clearTimeout(t)
  }, [open])
  // Les tâches arrivent après les pages : sans cela, Entrée ouvrait « Importer un planning » pour
  // « limiter » (audit du 16/11). La première tâche trouvée prend la sélection, sauf projet trouvé.
  const [selected, setSelected] = useState('')
  const firstTask = results.tasks?.[0]
  const taskPick = firstTask && projectHits.length === 0 ? `${text} tâche ${firstTask.name} ${firstTask.id}`.trim() : null
  // Un code trouvé prend la sélection : Entrée ouvre directement l'objet
  const codePick = codeHit ? `${text} ${codeHit.code} ${codeHit.title} ${codeHit.id}`.trim() : null
  useEffect(() => {
    if (codePick) setSelected(codePick)
    else if (taskPick) setSelected(taskPick)
  }, [codePick, taskPick])
  const run = (action: () => void) => () => {
    onOpenChange(false)
    action()
  }

  return (
    <Command.Dialog
      open={open}
      onOpenChange={onOpenChange}
      value={selected}
      onValueChange={setSelected}
      label={tr('Palette de commandes')}
      overlayClassName="fixed inset-0 z-60 bg-overlay"
      contentClassName="fixed top-[14vh] left-1/2 z-70 w-[min(600px,calc(100vw-32px))] -translate-x-1/2 overflow-hidden rounded-ui border border-line bg-surface text-ink shadow-pop"
    >
      <Command.Input
        value={text}
        onValueChange={setText}
        placeholder={tr('Rechercher une page, une tâche, une action, un message ou un document…')}
        className="h-12 w-full border-b border-line bg-transparent px-4 text-[length:var(--sl-text)] text-ink outline-none placeholder:text-muted"
      />
      <Command.List className="max-h-[50vh] overflow-y-auto p-1.5">
        <Command.Empty className="px-4 py-6 text-center text-muted">{tr('Aucun résultat')}</Command.Empty>
        {codeHit && codePick && (
          <Command.Item value={codePick} onSelect={run(() => (window.location.hash = codeHit.url))} className={objectItem}>
            <CodedName code={codeHit.code} name={codeHit.title} fixed />
            {codeHit.project && <span className={objectProject}><CodeMark code={codeHit.project_code} />{codeHit.project}</span>}
          </Command.Item>
        )}
        {projectHits.length > 0 && (
          <Command.Group heading={tr('Projets')} className={group}>
            {projectHits.map((p) => (
              <Command.Item key={p.id} value={`${text} projet ${p.name} ${p.id}`} onSelect={run(() => (window.location.hash = projectPath(p.id)))} className={item}>
                <CodedName code={p.code} name={p.name} fixed />
                {p.manager && <span className="shrink-0 pl-3 text-[length:var(--sl-text-min)] text-muted">{p.manager}</span>}
              </Command.Item>
            ))}
          </Command.Group>
        )}
        <Command.Group heading={tr('Aller à')} className={group}>
          {pages.map((r) => (
            <Command.Item key={r.id} value={`aller ${fullLabel(r)}`} onSelect={run(() => navigate(r.id))} className={item}>
              {fullLabel(r)}
            </Command.Item>
          ))}
        </Command.Group>
        {/* Réglages repliés (P6, 0.7.3) : fermés à l'écran, trouvés ici, ouverts par l'adresse */}
        {pages.some((r) => r.id === 'setup') && (
          <Command.Group heading={tr('Réglages')} className={group}>
            {FOLDED_SETTINGS.map((s) => (
              <Command.Item key={s.id} value={`réglage ${s.label} ${s.words}`} onSelect={run(() => (window.location.hash = settingHref(s)))} className={item}>
                {s.label}
              </Command.Item>
            ))}
            {SETTING_TABS.map((s) => (
              <Command.Item key={s.id} value={`réglage ${s.label} ${s.words}`} onSelect={run(() => (window.location.hash = tabHref(s.id)))} className={item}>
                {s.label}
              </Command.Item>
            ))}
          </Command.Group>
        )}
        {(results.tasks?.length ?? 0) > 0 && (
          <Command.Group heading={tr('Tâches et stories')} className={group}>
            {results.tasks!.map((t) => (
              <Command.Item
                key={t.id}
                value={`${text} tâche ${t.name} ${t.id}`}
                onSelect={run(() => {
                  // Une tâche (ou carte) s'ouvre dans sa fiche ; une story dans le backlog
                  window.location.hash = t.kind === 'story' ? `${projectPath(t.project_id)}/agile?vue=backlog&story=${t.id}` : `${planPath(t.project_id)}?tache=${t.id}`
                })}
                className={objectItem}
              >
                <CodedName code={t.code} name={`${t.kind === 'story' ? tr('Story · ') : t.kind === 'milestone' ? tr('Jalon · ') : ''}${t.name}`} fixed />
                <span className={objectProject}><CodeMark code={t.project_code} />{t.project}</span>
              </Command.Item>
            ))}
          </Command.Group>
        )}
        {results.files.length > 0 && (
          <Command.Group heading={tr('Documents')} className={group}>
            {results.files.map((f) => (
              <Command.Item key={f.id} value={`${text} document ${f.filename} ${f.id}`} onSelect={run(() => openDocument(f))} className={item}>
                <span className="min-w-0 truncate" title={f.filename}>{f.filename}</span>
                <span className="max-w-1/2 shrink-0 truncate pl-3 text-[length:var(--sl-text-min)] text-muted"><CodeMark code={f.project_code} />{f.project}</span>
              </Command.Item>
            ))}
          </Command.Group>
        )}
        {results.messages.length > 0 && (
          <Command.Group heading={tr('Échanges')} className={group}>
            {results.messages.map((m) => (
              <Command.Item key={m.id} value={`${text} message ${m.id}`} onSelect={run(() => openMessage(m))} className={item}>
                <span className="min-w-0 truncate">
                  <span className="font-medium">{m.author}</span> <span className="text-muted">· {m.excerpt}</span>
                </span>
                <span className="max-w-1/2 shrink-0 truncate pl-3 text-[length:var(--sl-text-min)] text-muted"><CodeMark code={m.project_code} />{m.project}</span>
              </Command.Item>
            ))}
          </Command.Group>
        )}
        {here && (
          <Command.Group heading={tr('Ce projet')} className={group}>
            <Command.Item value={`corbeille du projet restaurer supprimé ${here.name}`} onSelect={run(() => (window.location.hash = trashPath(here.id)))} className={item}>
              <span className="min-w-0 truncate">{tr('Corbeille du projet')}</span>
              <span className="shrink-0 pl-3 text-[length:var(--sl-text-min)] text-muted">{here.name}</span>
            </Command.Item>
          </Command.Group>
        )}
        <Command.Group heading={tr('Actions')} className={group}>
          {/* Saisie rapide (0.4.1, étude téléphone § 5) : selon le seul droit de créer une tâche */}
          {canCreate && (
            <Command.Item value="nouvelle tâche saisie rapide créer" onSelect={run(() => window.dispatchEvent(new CustomEvent('setline:create')))} className={item}>
              {tr('Nouvelle tâche')}
              <span className="shrink-0 pl-3 text-[length:var(--sl-text-min)] text-muted">C</span>
            </Command.Item>
          )}
          <Command.Item value="envoyer un retour anomalie idée" onSelect={run(onFeedback)} className={item}>{tr('Envoyer un retour')}</Command.Item>
        </Command.Group>
        <Command.Group heading={tr('Affichage')} className={group}>
          <Command.Item value="style registre" onSelect={run(() => prefs.setStyle('registre'))} className={item}>{tr('Style Registre')}{' '}{prefs.style === 'registre' && <span className="text-accent">{tr('actif')}</span>}
          </Command.Item>
          <Command.Item value="style pilotage" onSelect={run(() => prefs.setStyle('pilotage'))} className={item}>{tr('Style Pilotage')}{' '}{prefs.style === 'pilotage' && <span className="text-accent">{tr('actif')}</span>}
          </Command.Item>
          <Command.Item value="style éditorial" onSelect={run(() => prefs.setStyle('editorial'))} className={item}>{tr('Style Éditorial')}{' '}{prefs.style === 'editorial' && <span className="text-accent">{tr('actif')}</span>}
          </Command.Item>
          <Command.Item value="style tech" onSelect={run(() => prefs.setStyle('tech'))} className={item}>{tr('Style Tech')}{' '}{prefs.style === 'tech' && <span className="text-accent">{tr('actif')}</span>}
          </Command.Item>
          <Command.Item
            value="thème clair sombre basculer"
            onSelect={run(() => prefs.setTheme(prefs.theme === 'light' ? 'dark' : 'light'))}
            className={item}
          >{tr('Passer en thème {v}', { v: prefs.theme === 'light' ? tr('sombre') : tr('clair') })}</Command.Item>
          <Command.Item
            value="densité compacte confortable"
            onSelect={run(() => prefs.setDensity(prefs.density === 'compact' ? 'comfortable' : 'compact'))}
            className={item}
          >{tr('Affichage {v}', { v: prefs.density === 'compact' ? tr('confortable') : tr('compact') })}</Command.Item>
        </Command.Group>
      </Command.List>
    </Command.Dialog>
  )
}
