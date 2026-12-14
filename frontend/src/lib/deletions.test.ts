import { describe, expect, it } from 'vitest'

import type { Project } from '../api'
import { changeAsk, changeWeight, replacedBaseline } from './coherence'
import { setLangForTests } from './i18n'
import { removalText } from '../domains/projects/CrewPanel'
import { arbreComplet } from '../test/socle'

/**
 * Règle des suppressions (#180, demande du 4 novembre ; niveau ajouté en rc.26, B-39) :
 * - un objet qui va à la corbeille se supprime en un geste ; la notification propose « Annuler »
 *   (en-tête `X-Setline-Trash`, `start.tsx`). Une confirmation s'y ajoute seulement s'il emporte
 *   d'autres éléments (sous-tâches) ;
 * - une suppression définitive demande une confirmation qui nomme l'objet et ce qu'il entraîne
 *   (`askConfirm`, ou une fenêtre propre marquée « Confirmation : » quand il faut taper le nom) ;
 * - retirer un accès (membre de l'équipe, session, dépendance) : une confirmation qui nomme la
 *   personne et ce qu'elle perd, puis « Annuler » quand on peut le remettre (B-39) ;
 * - « nom » : les actions lourdes sur la cohérence d'un projet (le clore, changer de chef de
 *   projet, retirer son propre accès) demandent le nom ressaisi en minuscules (`askTyped`) ;
 * - « lien » : une préférence qui ne retire rien à personne (favori, mise en page) se refait en un
 *   geste, sans confirmation.
 * Une nouvelle suppression doit être classée ici, sinon ce test échoue.
 */
type Way = 'corbeille' | 'confirmer' | 'nom' | 'lien'

const RULES: Record<string, Way> = {
  // Corbeille du projet (backend : put_in_trash)
  'plan.remove': 'corbeille',
  'milestone.remove': 'corbeille',
  'risk.remove': 'corbeille',
  'agile.deleteSprint': 'corbeille',
  'agile.deleteStory': 'corbeille',
  'items.remove': 'corbeille',
  // Définitif : confirmation qui nomme l'objet
  'agenda.revokeFeed': 'confirmer',
  'apiAccess.revoke': 'confirmer',
  'apiAccess.revokeMine': 'confirmer',
  'apiAccess.removeApp': 'confirmer',
  'apiAccess.revokeGrant': 'confirmer',
  'apiAccess.revokeMyGrant': 'confirmer',
  'assistedAccess.revoke': 'confirmer',
  'agile.deleteRetro': 'confirmer',
  'featureDependencies.remove': 'confirmer',
  'ai.deleteExpert': 'confirmer',
  'ai.removeExpertDocument': 'confirmer',
  'benefits.remove': 'confirmer',
  'skills.remove': 'confirmer',
  'views.remove': 'confirmer',
  'groups.remove': 'confirmer',
  'groups.removeMember': 'confirmer',
  'budget.removeAuthorisation': 'confirmer',
  'budget.removeInvoice': 'confirmer',
  'budget.removeLine': 'confirmer',
  'funding.remove': 'confirmer',
  'budget.removeOrder': 'confirmer',
  'budget.removeSubcontract': 'confirmer',
  'channels.remove': 'confirmer',
  'compliance.removeTemplate': 'confirmer',
  'code.removeRepo': 'confirmer',
  'training.remove': 'confirmer',
  'training.reset': 'confirmer',
  'committees.remove': 'confirmer',
  'files.removeFolder': 'confirmer',
  'files.revoke': 'confirmer',
  'hosting.revokeToken': 'confirmer',
  'labels.remove': 'confirmer',
  'mailbox.remove': 'confirmer',
  // Version Pro (0.6.1) : jeton d'annuaire SCIM, abonnement webhook
  'scim.revoke': 'confirmer',
  'webhooks.remove': 'confirmer',
  'jira.removeSite': 'confirmer',
  'scheduledReports.remove': 'confirmer',
  'meetings.removeNote': 'confirmer',
  'meetings.removeRecording': 'confirmer',
  'platform.clearDataset': 'confirmer',
  'trialData.reset': 'confirmer',
  'platform.remove': 'confirmer',
  'platform.removeMaintenance': 'confirmer',
  'platform.removeNote': 'confirmer',
  'platform.removeRoadmap': 'confirmer',
  'planTemplates.remove': 'confirmer',
  'privacy.erase': 'confirmer',
  'procurement.removeAmendment': 'confirmer',
  'setup.remove': 'confirmer',
  'sites.remove': 'confirmer',
  'sso.remove': 'confirmer',
  'sso.removeGroup': 'confirmer',
  'threads.purgeFile': 'confirmer',
  'threads.remove': 'confirmer',
  'time.removeRate': 'confirmer',
  // Retrait d'un accès (B-39) : confirmation qui nomme la personne et ce qu'elle perd
  'crew.remove': 'confirmer',
  'teams.removeMember': 'confirmer',
  'teams.removeAbsence': 'confirmer',
  'dependencies.remove': 'confirmer',
  'platform.revokeSession': 'confirmer',
  'passkeys.remove': 'confirmer',
  'security.revoke': 'confirmer',
  'security.revokePerson': 'confirmer',
  // Pièce jointe retirée : restaurable, la notification propose « Annuler » (notifyWithUndo)
  'threads.removeFile': 'lien',
  // Préférence : rien n'est perdu, personne ne perd d'accès
  'dashboardLayout.reset': 'lien',
  'alerts.remove': 'lien',
  'favorites.remove': 'lien',
  // Lien entre objets (E32) : se repose en un geste depuis l'un ou l'autre objet
  'relations.remove': 'lien',
}

/** Suppressions qui retirent un accès ou une session à quelqu'un : jamais « lien » (B-39) */
const ACCESS = ['crew.remove', 'platform.revokeSession', 'security.revoke', 'security.revokePerson', 'privacy.erase', 'files.revoke', 'hosting.revokeToken', 'agenda.revokeFeed', 'sso.remove']

/**
 * Inventaire des actions qui touchent la cohérence d'un projet ou d'un accès sans rien supprimer
 * (B-39, point 4). `at` repère la ligne qui déclenche l'action ; la garde attendue doit se trouver
 * dans les lignes qui précèdent (même gestionnaire). « annuler » : un geste puis « Annuler ».
 */
const COHERENCE: { action: string; file: string; at: RegExp; way: 'nom' | 'confirmer' | 'annuler' }[] = [
  // Fiche projet (P4, 0.6.5 : dans ProjectSheet) : la garde est `guarded` de ProjectPage, qui suit
  // `lib/coherence.ts` (testé plus bas) et que la fiche reçoit telle quelle
  { action: 'Clore un projet (Terminé, Arrêté)', file: 'domains/projects/ProjectSheet.tsx', at: /void guarded\(\{ status \}/, way: 'nom' },
  { action: 'Changer de chef de projet', file: 'domains/projects/ProjectSheet.tsx', at: /void guarded\(\{ manager: /, way: 'nom' },
  { action: 'Changer la visibilité', file: 'domains/projects/ProjectSheet.tsx', at: /void guarded\(\{ visibility \}/, way: 'confirmer' },
  // Retirer son propre rôle d'organisation : le nom de l'organisation à taper
  { action: 'Retirer son propre accès', file: 'domains/organisation/CrewPage.tsx', at: /if \(ok\) patch\.mutate\(\{ person, body \}\)$/, way: 'nom' },
  { action: 'Désactiver un compte, baisser un rôle', file: 'domains/organisation/CrewPage.tsx', at: /if \(ok\) patch\.mutate\(\{ person, body \}, \{ onSuccess/, way: 'confirmer' },
  // Méthode : fenêtre propre avec l'aperçu de la conversion, réservée à l'administrateur
  { action: 'Changer la méthode', file: 'components/MethodControl.tsx', at: /onConvert\(to\)/, way: 'confirmer' },
  // Plan de référence : la confirmation nomme celui qu'il remplace
  { action: 'Valider un arbitrage (écran Arbitrage)', file: 'domains/arbitrage/PeakPage.tsx', at: /onValidate=\{\(reason\) => validate\.mutateAsync\(reason\)\}/, way: 'confirmer' },
  { action: 'Valider une option (atelier)', file: 'domains/arbitrage/WorkshopPage.tsx', at: /if \(ok\) validate\.mutate\(s\)/, way: 'confirmer' },
  // Le reste de la fiche (dates, avancement, type, plan, icône, météo) : un geste puis « Annuler »
  { action: 'Autres champs de la fiche', file: 'domains/projects/useProject.ts', at: /patch\.mutate\(body, \{ onSuccess: \(\) => notifyWithUndo/, way: 'annuler' },
  // Import : seulement dans un projet sans planning, il ne remplace jamais rien
  { action: 'Importer un planning', file: 'domains/planning/ImportPage.tsx', at: /qui n\\'ont pas encore de planning détaillé/, way: 'annuler' },
]
const GUARD: Record<'nom' | 'confirmer' | 'annuler', RegExp> = {
  nom: /askTyped\(/,
  confirmer: /askConfirm\(|Confirmation :|<DialogContent|<FormShell/,
  annuler: /notifyWithUndo|n\\'ont pas encore de planning/,
}

const sources = import.meta.glob('../**/*.{ts,tsx}', { query: '?raw', import: 'default', eager: true }) as Record<string, string>
const screens = Object.entries(sources).filter(([path]) => !/\.test\.tsx?$/.test(path) && !path.endsWith('/api.ts'))

/** `api.x.remove…`, ou l'appel d'un domaine de la version Pro (`webhooksApi.remove…`, 0.6.1) */
const DESTRUCTIVE = /\b(?:api\.(\w+)|([a-z]\w*)Api)\.((?:remove|delete|revoke|clear|erase|purge|reset)\w*)\b/g
const CONFIRMED = /askConfirm\(|Confirmation :/
/** Lignes, avant le déclenchement, où la confirmation doit se trouver (même gestionnaire) */
const WINDOW = 12

interface Use {
  path: string
  method: string
  line: number
}

function uses(): Use[] {
  const found: Use[] = []
  for (const [path, text] of screens) {
    const lines = text.split('\n')
    lines.forEach((l, i) => {
      for (const m of l.matchAll(DESTRUCTIVE)) found.push({ path, method: `${m[1] ?? m[2]}.${m[3]}`, line: i })
    })
  }
  return found
}

/** Les lignes qui déclenchent la suppression : la mutation qui l'enveloppe, ou l'appel même */
function triggers(lines: string[], line: number): number[] {
  for (let i = line; i >= Math.max(0, line - 3); i--) {
    const def = /const (\w+) = useMutation\(/.exec(lines[i])
    if (!def) continue
    // Le composant qui déclare la mutation, jusqu'à la fonction suivante du fichier
    let end = lines.findIndex((l, j) => j > i && /^(export )?function /.test(l))
    if (end < 0) end = lines.length
    const call = new RegExp(`\\b${def[1]}\\.mutate(Async)?\\(`)
    const found: number[] = []
    for (let j = i + 1; j < end; j++) if (call.test(lines[j])) found.push(j)
    return found
  }
  return [line]
}

describe('suppressions (#180)', () => {
  it('chaque suppression de l’interface est classée (corbeille, confirmation ou simple lien)', () => {
    const unknown = [...new Set(uses().map((u) => u.method))].filter((m) => !(m in RULES)).sort()
    expect(unknown).toEqual([])
  })

  // Les règles citent aussi des appels de la console et de la version Pro, absentes du socle publié
  it.runIf(arbreComplet)('la liste ne garde que des suppressions encore appelées', () => {
    const used = new Set(uses().map((u) => u.method))
    expect(Object.keys(RULES).filter((m) => !used.has(m)).sort()).toEqual([])
  })

  it('une suppression définitive demande une confirmation qui nomme l’objet', () => {
    const missing: string[] = []
    for (const u of uses().filter((x) => RULES[x.method] === 'confirmer')) {
      const lines = sources[u.path].split('\n')
      const points = triggers(lines, u.line)
      if (!points.length) missing.push(`${u.path}:${u.line + 1} ${u.method} (jamais déclenchée)`)
      for (const p of points) {
        const before = lines.slice(Math.max(0, p - WINDOW), p + 1).join('\n')
        if (!CONFIRMED.test(before)) missing.push(`${u.path}:${p + 1} ${u.method}`)
      }
    }
    expect(missing).toEqual([])
  })

  it('aucune suppression classée « lien » ne retire un accès (B-39)', () => {
    expect(ACCESS.filter((m) => RULES[m] === 'lien' || !(m in RULES))).toEqual([])
  })

  it('le balayage sur mobile ne supprime jamais ni ne clôt', () => {
    const swipe = sources['../components/ui/SwipeRow.tsx']
    expect(swipe).toBeTruthy()
    // Les couleurs du geste n'ont pas celle du danger : supprimer passe par le menu (appui long)
    expect(/tone: 'calm' \| 'swell' \| 'accent'/.test(swipe)).toBe(true)
    const commits = screens.flatMap(([path, text]) =>
      text.includes('<SwipeRow') ? [...text.matchAll(/onCommit: \(\) => ([^}\n]*)/g)].map((m) => `${path}: ${m[1]}`) : [],
    )
    expect(commits.length).toBeGreaterThan(0)
    expect(commits.filter((c) => /remove|delete|purge|erase|revoke/i.test(c))).toEqual([])
  })
})

describe('actions de cohérence sans suppression (B-39, catégorie « nom à taper »)', () => {
  const at = (file: string) => sources[`../${file}`]

  it.each(COHERENCE)('$action : $way', ({ file, at: marker, way }) => {
    const text = at(file)
    expect(text, file).toBeTruthy()
    const lines = text.split('\n')
    const line = lines.findIndex((l) => marker.test(l))
    expect(line, `${file} : ${marker}`).toBeGreaterThanOrEqual(0)
    // Fiche projet : la garde est la fonction `guarded` de ProjectPage, passée à la fiche, qui
    // suit lib/coherence.ts
    const page = at('domains/projects/ProjectPage.tsx').split('\n')
    const guard = page.findIndex((l) => /const guarded = async/.test(l))
    if (marker.source.startsWith('void guarded')) expect(page.some((l) => /<ProjectSheet [^>]*guarded=\{guarded\}/.test(l))).toBe(true)
    const before = marker.source.startsWith('void guarded')
      ? page.slice(guard, guard + 8).join('\n')
      : lines.slice(Math.max(0, line - (file.endsWith('MethodControl.tsx') ? 60 : WINDOW + 4)), line + 1).join('\n')
    expect(GUARD[way].test(before), `${file}:${line + 1}`).toBe(true)
  })

  it('le balayage sur mobile ne déclenche aucune action de cohérence', () => {
    const commits = screens.flatMap(([path, text]) =>
      text.includes('<SwipeRow') ? [...text.matchAll(/onCommit: \(\) => ([^}\n]*)/g)].map((m) => `${path}: ${m[1]}`) : [],
    )
    expect(commits.filter((c) => /guarded|status|manager|visibility|validate|patch\.mutate|crew|change\(/i.test(c))).toEqual([])
  })

  const p = { name: 'Wi-Fi des écoles', status: 'active', manager: 'Claire Martin', visibility: 'open' } as Pick<Project, 'name' | 'status' | 'manager' | 'visibility'>

  it('clore ou arrêter un projet demande son nom ; le suspendre ou le rouvrir, non', () => {
    setLangForTests('fr')
    expect(changeWeight(p, { status: 'done' })).toBe('nom')
    expect(changeWeight(p, { status: 'stopped' })).toBe('nom')
    expect(changeWeight(p, { status: 'suspended' })).toBe('annuler')
    expect(changeWeight({ ...p, status: 'done' }, { status: 'active' })).toBe('annuler')
    expect(changeAsk(p, { status: 'done' })?.title).toBe('Passer « Wi-Fi des écoles » à l’état terminé ?')
  })

  it('changer de chef de projet demande le nom ; en désigner un premier, non', () => {
    expect(changeWeight(p, { manager: 'Paul Durand' })).toBe('nom')
    expect(changeWeight(p, { manager: null })).toBe('nom')
    expect(changeWeight(p, { manager: ' Claire Martin ' })).toBe('annuler')
    expect(changeWeight({ ...p, manager: null }, { manager: 'Paul Durand' })).toBe('annuler')
    expect(changeAsk(p, { manager: 'Paul Durand' })?.text).toContain('Claire Martin n’est plus chef de projet de « Wi-Fi des écoles »')
  })

  it('la visibilité demande une confirmation qui dit qui perd l’accès', () => {
    expect(changeWeight(p, { visibility: 'confidential' })).toBe('confirmer')
    expect(changeAsk(p, { visibility: 'confidential' })?.text).toContain('introuvable')
    expect(changeAsk({ ...p, visibility: 'confidential' }, { visibility: 'open' })?.text).not.toContain('introuvable')
    expect(changeWeight(p, { progress: 40 })).toBe('annuler')
    expect(changeAsk(p, { end_date: '2027-01-01' })).toBeNull()
  })

  it('valider un arbitrage nomme le plan de référence remplacé', () => {
    expect(replacedBaseline(null)).toBe('Ce sera le premier plan validé de l’organisation.')
    expect(replacedBaseline({ created_at: '2026-10-02T09:30:00Z', author: 'Nadia Benali', reason: null })).toMatch(/^Il remplace le plan validé du .+, par Nadia Benali\.$/)
  })

  it('retirer un membre nomme la personne, son rôle et ses tâches attribuées', () => {
    const m = { user: { id: 'u', name: 'Paul Durand' }, team: null, role: 'contributor' } as unknown as Parameters<typeof removalText>[0]
    const text = removalText(m, 'Wi-Fi des écoles', 3)
    expect(text).toContain('Paul Durand perd son rôle de contributeur sur « Wi-Fi des écoles »')
    expect(text).toContain('3 tâches attribuées restent à son nom')
    expect(text).toContain('annuler')
    expect(removalText(m, 'X', 0)).toContain('Aucune tâche ne lui est attribuée.')
    expect(removalText(m, 'X', null)).not.toContain('tâche')
  })
})
