import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

import { SECURITY_HEADERS } from './csp'

// Identité de livraison (audit du 30 octobre, T1) : commit, version et date du build de
// l'interface, donnés par l'image (arguments BUILD et RELEASE du Dockerfile) ; « dev » sinon
const build = process.env.SETLINE_BUILD || 'dev'
const release = process.env.SETLINE_RELEASE || ''
const builtAt = process.env.SETLINE_BUILT_AT || new Date().toISOString().slice(0, 16) + 'Z'

// Console Setlines (rc.22, #177) : seconde entrée, construite à part (« vite build --mode console »)
// dans dist-console ; l'application ne livre pas la console, ni l'inverse
export default defineConfig(({ mode }) => ({
  // La console a ses propres fichiers publics (manifeste, service worker, icônes) : rien de
  // l'application n'y est livré, ni l'inverse (lot CE)
  publicDir: mode === 'console' ? 'public-console' : 'public',
  define: {
    __SETLINE_BUILD__: JSON.stringify(build),
    __SETLINE_RELEASE__: JSON.stringify(release),
    __SETLINE_BUILT_AT__: JSON.stringify(builtAt),
  },
  plugins: [
    react(),
    tailwindcss(),
    // Le même identifiant dans la page servie : le contrôle après déploiement compare la page et l'API
    {
      name: 'setline-build-meta',
      transformIndexHtml: (html) =>
        html.replace('</head>', `    <meta name="setline-build" content="${build}" />\n  </head>`),
    },
  ],
  server: {
    proxy: {
      '/api': process.env.SETLINE_API_URL ?? (mode === 'console' ? 'http://localhost:8100' : 'http://localhost:8000'),
    },
  },
  build: {
    ...(mode === 'console' ? { outDir: 'dist-console', rollupOptions: { input: 'console.html' } } : {}),
    // Polices toujours servies comme fichiers : la CSP n'accepte pas les polices en data:
    assetsInlineLimit: (file) => (/\.woff2?$/.test(file) ? false : undefined),
  },
  // Recette du build (« npm run preview ») avec les mêmes en-têtes que nginx
  preview: {
    headers: SECURITY_HEADERS,
    proxy: {
      '/api': process.env.SETLINE_API_URL ?? 'http://localhost:8000',
    },
  },
  test: {
    include: ['src/**/*.test.ts', 'src/**/*.test.tsx', 'csp.test.ts', 'instance-libelle.test.ts'],
    // Couverture publiée sans seuil (B-15, rc.26) : npm run test:coverage
    coverage: {
      provider: 'v8',
      include: ['src/**'],
      reporter: ['text-summary', 'json-summary'],
    },
  },
}))
