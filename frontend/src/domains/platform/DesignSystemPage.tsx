import { useEffect, useState, type ReactNode } from 'react'

import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { Badge, Kbd } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Dialog, DialogClose, DialogContent, DialogTrigger } from '../../components/ui/Dialog'
import { Menu, MenuContent, MenuItem, MenuLabel, MenuSeparator, MenuTrigger } from '../../components/ui/Menu'
import { Segmented, Tab, TabContent, TabList, Tabs } from '../../components/ui/Tabs'
import { notifyWithUndo, toast } from '../../components/ui/toast'
import { WeatherBadge, WeatherIcon } from '../../components/WeatherIcon'
import { usePreferences } from '../../lib/preferences'
import { tr } from '../../lib/i18n'
import { ButtonDemo } from './catalogue/ButtonDemo'
import { FieldDemo } from './catalogue/FieldDemo'
import { FormShellDemo } from './catalogue/FormShellDemo'
import { DataTableDemo } from './catalogue/DataTableDemo'
import { StatesDemo } from './catalogue/StatesDemo'
import { BadgeDemo } from './catalogue/BadgeDemo'
import { CardDemo } from './catalogue/CardDemo'
import { DetailDemo } from './catalogue/DetailDemo'
import { MetricsDemo } from './catalogue/MetricsDemo'

const colorTokens = [
  ['--sl-bg', tr('Fond')],
  ['--sl-surface', tr('Surface')],
  ['--sl-sunken', tr('Surface en creux')],
  ['--sl-line', tr('Trait')],
  ['--sl-ink', tr('Texte')],
  ['--sl-muted', tr('Texte secondaire')],
  ['--sl-accent', tr('Accent, actions')],
  ['--sl-brand', tr('Marque')],
  ['--sl-calm', tr('Calme')],
  ['--sl-swell', tr('Houle')],
  ['--sl-rough', tr('Grosse mer')],
] as const

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card className="flex flex-col gap-4 p-5">
      <h2 className="m-0 text-[length:var(--sl-card-title)] font-display-style">{title}</h2>
      {children}
    </Card>
  )
}

function useTokenValues(names: readonly string[]): Record<string, string> {
  const prefs = usePreferences()
  const [values, setValues] = useState<Record<string, string>>({})
  useEffect(() => {
    const id = requestAnimationFrame(() => {
      const css = getComputedStyle(document.documentElement)
      setValues(Object.fromEntries(names.map((n) => [n, css.getPropertyValue(n).trim()])))
    })
    return () => cancelAnimationFrame(id)
  }, [names, prefs.style, prefs.theme, prefs.density])
  return values
}

export function DesignSystemPage() {
  const prefs = usePreferences()
  const values = useTokenValues(colorTokens.map(([n]) => n))

  return (
    <div className="flex flex-col gap-6">
      <ScreenHeader
        title={tr('Design system')}
        note={tr('Un style est un jeu de jetons : les composants ne lisent que ces variables. Changez de style, de thème ou de densité ici : toute la page, et toute l\'application, suit.')}
      >
        <div className="flex flex-wrap gap-2">
          <Segmented label={tr('Style')} value={prefs.style} onChange={prefs.setStyle} options={[['registre', tr('Registre')], ['pilotage', tr('Pilotage')], ['editorial', tr('Éditorial')], ['tech', tr('Tech')]]} />
          <Segmented label={tr('Thème')} value={prefs.theme} onChange={prefs.setTheme} options={[['light', tr('Clair')], ['dark', tr('Sombre')]]} />
          <Segmented label={tr('Densité')} value={prefs.density} onChange={prefs.setDensity} options={[['comfortable', tr('Confortable')], ['compact', tr('Compacte')]]} />
        </div>
      </ScreenHeader>

      <Section title={tr('Couleurs')}>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {colorTokens.map(([name, label]) => (
            <div key={name} className="flex flex-col gap-1.5">
              <div className="h-14 rounded-ui-sm border border-line" style={{ background: `var(${name})` }} />
              <span className="font-medium">{label}</span>
              <span className="font-data text-[length:var(--sl-text-min)] text-muted">
                {name} · {values[name] ?? '…'}
              </span>
            </div>
          ))}
        </div>
        <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Les trois couleurs de météo gardent le même sens dans tous les styles ; seules leurs nuances s\'adaptent au fond.')}</p>
      </Section>

      <Section title={tr('Typographie')}>
        <div className="flex flex-col gap-3">
          <span className="text-[2.6em] leading-tight font-display-style">{tr('Titre de page')}</span>
          <span className="text-[length:var(--sl-card-title)] font-display-style">{tr('Titre de section')}</span>
          <span>{tr('Texte courant : la fiche projet se lit en trente secondes.')}</span>
          <span className="text-muted">{tr('Texte secondaire : programme, méthode, équipe.')}</span>
          <span className="font-data">{tr('Données : 1,42 M€ · +3 sem. · 72 %')}</span>
        </div>
      </Section>

      <Section title={tr('Météo : l\'état de la mer')}>
        <div className="flex flex-wrap items-center gap-3">
          <WeatherBadge weather="calm" />
          <WeatherBadge weather="swell" />
          <WeatherBadge weather="rough" />
          <span className="ml-4 flex items-center gap-3">
            <WeatherIcon weather="calm" size={16} />
            <WeatherIcon weather="swell" size={16} />
            <WeatherIcon weather="rough" size={16} />
            <span className="text-muted">{tr('lisibles en tout petit')}</span>
          </span>
        </div>
      </Section>

      {/* Briques de la 0.7.1 : chaque lot livre sa démonstration dans catalogue/ (cahier 0.7, § 1.7) */}
      <Section title={tr('Boutons')}>
        <ButtonDemo />
      </Section>

      <Section title={tr('Champs et erreurs')}>
        <FieldDemo />
      </Section>

      <Section title={tr('Fenêtres de saisie')}>
        <FormShellDemo />
      </Section>

      {/* Briques de la 0.7.2 (cahier 0.7, § 7 à 10) */}
      <Section title={tr('États et messages')}>
        <StatesDemo />
      </Section>

      <Section title={tr('Tableau commun')}>
        <DataTableDemo />
      </Section>

      {/* Briques de la 0.7.3 : variantes fermées (plan-0.7.3.md, lot 1) */}
      <Section title={tr('Cartes')}>
        <CardDemo />
      </Section>

      <Section title={tr('Pastilles')}>
        <BadgeDemo />
      </Section>

      <Section title={tr('Chiffres clés')}>
        <MetricsDemo />
      </Section>

      <Section title={tr('Plis')}>
        <DetailDemo />
      </Section>

      <Section title={tr('Onglets, menu, fenêtre, notification')}>
        <Tabs defaultValue="synthese" className="flex flex-col gap-3">
          <TabList label={tr('Fiche projet')}>
            <Tab value="synthese">{tr('Synthèse')}</Tab>
            <Tab value="planning">{tr('Planning')}</Tab>
            <Tab value="budget">{tr('Budget')}</Tab>
          </TabList>
          <TabContent value="synthese" className="text-muted">{tr('Contenu de la synthèse.')}</TabContent>
          <TabContent value="planning" className="text-muted">{tr('Contenu du planning.')}</TabContent>
          <TabContent value="budget" className="text-muted">{tr('Contenu du budget.')}</TabContent>
        </Tabs>
        <div className="flex flex-wrap gap-2">
          <Menu>
            <MenuTrigger asChild>
              <Button>{tr('Actions du projet')}</Button>
            </MenuTrigger>
            <MenuContent>
              <MenuLabel>{tr('Portail citoyen')}</MenuLabel>
              <MenuItem onSelect={() => toast(tr('Fiche ouverte'))}>{tr('Ouvrir la fiche')}</MenuItem>
              <MenuItem onSelect={() => toast(tr('Passage en Arbitrage'))}>{tr('Arbitrage')}</MenuItem>
              <MenuSeparator />
              <MenuItem onSelect={() => notifyWithUndo(tr('Projet suspendu'), () => toast(tr('Suspension annulée')))}>{tr('Suspendre')}</MenuItem>
            </MenuContent>
          </Menu>
          <Dialog>
            <DialogTrigger asChild>
              <Button>{tr('Ouvrir une fenêtre')}</Button>
            </DialogTrigger>
            <DialogContent title={tr('Confirmer l\'arbitrage')} description={tr('Trois projets glissent de 2 à 5 semaines.')}>
              <div className="flex justify-end gap-2">
                <DialogClose asChild>
                  <Button variant="ghost">{tr('Abandonner')}</Button>
                </DialogClose>
                <DialogClose asChild>
                  <Button variant="primary" onClick={() => toast.success(tr('Scénario validé'))}>{tr('Valider le scénario')}</Button>
                </DialogClose>
              </div>
            </DialogContent>
          </Dialog>
          <Button onClick={() => notifyWithUndo(tr('Tâche déplacée au 12 mars'), () => toast(tr('Déplacement annulé')))}>{tr('Notification avec « Annuler »')}</Button>
        </div>
        <p className="m-0 text-muted">{tr('Partout dans l\'application :')}{' '}<Kbd>{tr('Ctrl K')}</Kbd>{' '}{tr('ouvre la palette de commandes.')}</p>
      </Section>

      <Section title={tr('Vocabulaire')}>
        <div className="flex flex-wrap gap-2">
          <Badge tone="accent">{tr('Programme')}</Badge>
          <Badge tone="accent">{tr('Planning')}</Badge>
          <Badge tone="accent">{tr('Arbitrage')}</Badge>
          <Badge tone="accent">{tr('Démarrage')}</Badge>
        </div>
        <p className="m-0 text-muted">{tr('Le mot surf donne l\'identité, le mot français dit la fonction : toujours côte à côte.')}</p>
      </Section>
    </div>
  )
}
