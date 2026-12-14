// @vitest-environment jsdom
// Raccourcis à une touche désactivables (RGAA 12.10, 0.7.2) : « c » et « [ » se taisent une fois coupés.
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { describe, expect, it } from 'vitest'

import { PreferencesProvider, usePreferences } from '../lib/preferences'
import { isCreateShortcut, isPlainKey } from './QuickCreate'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

describe('raccourcis à une touche', () => {
  it('actifs par défaut, coupés par la préférence, retenus', async () => {
    localStorage.removeItem('setline.shortcuts')
    let prefs: ReturnType<typeof usePreferences> | null = null
    const Probe = () => {
      prefs = usePreferences()
      return null
    }
    const box = document.createElement('div')
    const root = createRoot(box)
    await act(async () => root.render(<PreferencesProvider><Probe /></PreferencesProvider>))
    const key = (k: string) => new KeyboardEvent('keydown', { key: k })
    expect(isCreateShortcut(key('c'))).toBe(true)
    await act(async () => prefs!.setShortcuts(false))
    expect(isCreateShortcut(key('c'))).toBe(false)
    expect(isPlainKey(key('['), true)).toBe(false)
    expect(localStorage.getItem('setline.shortcuts')).toBe('off')
    await act(async () => prefs!.setShortcuts(true))
    expect(isCreateShortcut(key('c'))).toBe(true)
    act(() => root.unmount())
  })
})
