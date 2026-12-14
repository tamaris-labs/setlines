import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { tr } from './i18n'

export type StyleName = 'registre' | 'pilotage' | 'editorial' | 'tech'
export type ThemeName = 'light' | 'dark'
export type DensityName = 'comfortable' | 'compact'

interface Preferences {
  style: StyleName
  theme: ThemeName
  density: DensityName
  /** Style proposé par l'organisation (0.1.2) ; null : celui de l'application */
  orgStyle: StyleName | null
  /** La personne a choisi son style : celui de l'organisation ne s'applique plus */
  ownStyle: boolean
  setStyle: (value: StyleName) => void
  setOrgStyle: (value: StyleName | null) => void
  /** Oublie le choix personnel : le style de l'organisation (ou de l'application) revient */
  resetStyle: () => void
  setTheme: (value: ThemeName) => void
  setDensity: (value: DensityName) => void
  /** Raccourcis à une touche (« c », « [ ») : désactivables (RGAA 12.10, 0.7.2) */
  shortcuts: boolean
  setShortcuts: (value: boolean) => void
}

/** État des raccourcis à une touche, lu hors de React par le clavier (`isPlainKey`) */
let singleKeys = true
export const singleKeyShortcuts = () => singleKeys

const PreferencesContext = createContext<Preferences | null>(null)

function read<T extends string>(key: string, allowed: readonly T[], fallback: T): T {
  try {
    const value = localStorage.getItem(key)
    return allowed.includes(value as T) ? (value as T) : fallback
  } catch {
    return fallback
  }
}

function write(key: string, value: string | null) {
  try {
    if (value === null) localStorage.removeItem(key)
    else localStorage.setItem(key, value)
  } catch {
    /* stockage indisponible : le choix vaut pour la session */
  }
}

const STYLES = ['registre', 'pilotage', 'editorial', 'tech'] as const

/** Style choisi par la personne, ou null. Avant la 0.1.2, le style était toujours écrit : seul
 *  un style autre que « Registre », l'ancien défaut, y valait un choix. */
function ownChoice(): StyleName | null {
  const choice = read<StyleName | ''>('setline.style.choice', STYLES, '')
  if (choice) return choice
  // Reprise unique de l'ancienne clé, effacée ensuite pour ne plus passer pour un choix
  const before = read<StyleName | ''>('setline.style.v3', STYLES, '')
  write('setline.style.v3', null)
  const kept = legacyChoice(before)
  if (kept) write('setline.style.choice', kept)
  return kept
}

/** Ancienne clé (toujours écrite avant la 0.1.2) : seul un style autre que « Registre », le
 *  défaut d'alors, y valait un choix de la personne. */
export function legacyChoice(before: StyleName | ''): StyleName | null {
  return before && before !== 'registre' ? before : null
}

/** Style affiché : celui de la personne, sinon celui de l'organisation, sinon « Registre ». */
export function effectiveStyle(choice: StyleName | null, org: StyleName | null): StyleName {
  return choice ?? org ?? 'registre'
}

/** Préférences d'affichage : elles ne changent que les attributs lus par les jetons. */
export function PreferencesProvider({ children }: { children: ReactNode }) {
  // Style : celui que la personne a choisi, sinon celui que propose l'organisation (0.1.2),
  // sinon « Registre » (docs/etudes/style-et-actions-compactes.md)
  const [choice, setChoice] = useState<StyleName | null>(ownChoice)
  const [orgStyle, setOrgStyle] = useState<StyleName | null>(null)
  const style = effectiveStyle(choice, orgStyle)

  const [theme, setTheme] = useState<ThemeName>(() =>
    read('setline.theme', ['light', 'dark'], 'light'),
  )
  const [density, setDensity] = useState<DensityName>(() =>
    // Style dense par défaut (lot CI) : nouvelle clé, pour qu'un ancien réglage écrit
    // automatiquement ne l'empêche pas ; un choix fait depuis reste respecté
    read('setline.density.v2', ['comfortable', 'compact'], 'compact'),
  )

  const [shortcuts, setShortcuts] = useState<boolean>(() => read('setline.shortcuts', ['on', 'off'], 'on') === 'on')
  useEffect(() => {
    singleKeys = shortcuts
    write('setline.shortcuts', shortcuts ? 'on' : 'off')
  }, [shortcuts])

  useEffect(() => {
    const root = document.documentElement
    root.dataset.style = style
    root.dataset.theme = theme
    root.dataset.density = density
    write('setline.theme', theme)
    write('setline.density.v2', density)
  }, [style, theme, density])

  const value = useMemo(() => {
    const setStyle = (value: StyleName) => {
      write('setline.style.choice', value)
      setChoice(value)
    }
    const resetStyle = () => {
      write('setline.style.choice', null)
      setChoice(null)
    }
    return { style, theme, density, orgStyle, ownStyle: choice !== null, setStyle, setOrgStyle, resetStyle, setTheme, setDensity, shortcuts, setShortcuts }
  }, [style, theme, density, orgStyle, choice, shortcuts])
  return <PreferencesContext.Provider value={value}>{children}</PreferencesContext.Provider>
}

export function usePreferences(): Preferences {
  const value = useContext(PreferencesContext)
  if (!value) throw new Error(tr('usePreferences doit être utilisé dans PreferencesProvider'))
  return value
}
