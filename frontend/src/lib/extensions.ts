/**
 * Points d'extension de l'interface (0.6.0, lot 1) : la version Pro s'y inscrit, le socle les lit.
 *
 * Le socle n'importe jamais `src/pro/` (`scripts/structure.py imports`) : il le trouve par
 * `import.meta.glob`, qui ne rend rien quand le dossier est absent (paquet du socle, construit
 * sans `src/pro/`). Chaque entrée est facultative : sans elle, l'écran, le panneau ou l'export
 * n'apparaît pas, et le reste de l'écran est inchangé.
 */
import type { ComponentType } from 'react'
import type { PlanView, ProFunction } from '../api'
import type { Palette } from './exports'
import type { Slide } from './instances'
import type { Column } from './plan'
import type { Line } from './planExport'
import { useHidden } from './modules'

export interface ProExtensions {
  /** Écran Compétences (`#/competences`) */
  SkillsPage?: ComponentType
  /** « Remplacé pendant l'absence par », sous une absence de l'équipe (0.6.1) */
  DeputyPicker?: ComponentType<{ absenceId: string; owner?: string }>
  /** Lien avec le dépôt de code, dans Réglages */
  CodeLinkPanel?: ComponentType
  /** Jira en lecture : sites déclarés, dans Réglages, sous le dépôt de code (0.6.3) */
  JiraPanel?: ComponentType
  /** Epic Jira reliée à une tâche et son décompte, dans la fiche de la tâche (0.6.3) */
  TaskJira?: ComponentType<{ taskId: string; projectId: string }>
  /** Support de séance ou de rituel en PowerPoint */
  slidesToPptx?: (slides: Slide[], palette: Palette, footer: string) => Promise<Blob>
  /** Dépôt et état de la licence, carte « Version Pro » de Réglages › Fonctions (maquette 2) */
  LicencePanel?: ComponentType<{ functions: ProFunction[] }>
  /** Bandeau d'échéance de la licence, sous l'en-tête (maquette 3) */
  LicenceNotice?: ComponentType
  /** Annuaire SCIM : jetons d'annuaire, dans Réglages › Connexion (0.6.1) */
  ScimPanel?: ComponentType
  /** Webhooks : abonnements des outils de l'organisation, dans Réglages › Canaux (0.6.1) */
  WebhooksPanel?: ComponentType
  /** Envois mensuels du tableau de bord ou du dossier, dans Réglages › Canaux (0.6.3) */
  ScheduledReportsPanel?: ComponentType
  /** Mutualisation, côté membre : invitations et partages, dans Réglages › Fonctions (0.6.4) */
  GroupMembershipPanel?: ComponentType
  /** Mutualisation, côté plateforme : groupes d'organisations de l'instance (0.6.4) */
  GroupsPlatformPanel?: ComponentType
  /** Mutualisation, côté tête : panorama du groupe, sous la liste des projets (0.6.4) */
  GroupPanorama?: ComponentType
  /** Répartition de la capacité d'un incrément à l'échelle, sous « Features et objectifs » (0.6.7) */
  CapacitySplitPanel?: ComponentType<{ programmeId: string; incrementId: string }>
  /** Dépendances entre features d'un incrément, vue « Dépendances et risques » (0.6.8) */
  FeatureDependenciesPanel?: ComponentType<{ programmeId: string; incrementId: string; mobile?: boolean }>
  /** Plan pluriannuel en PowerPoint */
  planToPptx?: (all: Line[][], cols: Column[], view: PlanView, palette: Palette) => Promise<Blob>
}

const found = import.meta.glob<{ default: ProExtensions }>('../pro/index.ts', { eager: true })

/** Ce que la version Pro ajoute ; un objet vide dans le paquet du socle */
export const pro: ProExtensions = Object.values(found)[0]?.default ?? {}

/** Export PowerPoint ouvert : version Pro présente et module montré (la licence l'ouvre) */
export const pptxShown = (hidden: Set<string>) => Boolean(pro.slidesToPptx) && !hidden.has('pptx')

/** Même question, depuis la personne connectée (crochet React) */
export const usePptxShown = (me: Parameters<typeof useHidden>[0]) => pptxShown(useHidden(me))
