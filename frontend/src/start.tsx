/** Démarrage de l'application, une fois la langue chargée (voir main.tsx). */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import { App } from './App'
import { ApiError, listenTrash } from './api'
import { notifyWithUndo, toast } from './components/ui/toast'
import { PreferencesProvider } from './lib/preferences'
import { registerPwa } from './lib/pwa'
import { restoreDeleted } from './lib/restore'
import { tr } from './lib/i18n'

registerPwa()

const queryClient = new QueryClient({
  // Un seul nouvel essai, et aucun pour un refus ou un introuvable (4xx) : l'écran le dit tout
  // de suite au lieu de garder son squelette une seconde de plus (0.7.2, panel d'avant)
  defaultOptions: { queries: { staleTime: 30_000, retry: (n, e) => n < 1 && !(e instanceof ApiError && e.status < 500) } },
})

// Toute suppression s'annule (lot CA, décision du 30 octobre) : une seule notification, partout
listenTrash((id, label) =>
  notifyWithUndo(tr('Supprimé : {label}', { label }), async () => {
    try {
      await restoreDeleted(queryClient, id)
      toast.success(tr('Restauré : {label}', { label }))
    } catch (e) {
      toast.error((e as Error).message)
    }
  }),
)

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <PreferencesProvider>
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>
    </PreferencesProvider>
  </StrictMode>,
)
