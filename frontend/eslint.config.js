// Contrôle du code des écrans (étude méthode et dette, A3.1) : règles recommandées de JavaScript
// et de TypeScript, et les deux règles des hooks de React. La dette relevée le jour de la mise en
// place est gelée dans eslint-suppressions.json : une erreur nouvelle fait échouer la CI, une
// erreur corrigée se retire avec « npx eslint . --prune-suppressions ».
//   npm run lint
import js from '@eslint/js'
import { defineConfig } from 'eslint/config'
import reactHooks from 'eslint-plugin-react-hooks'
import globals from 'globals'
import tseslint from 'typescript-eslint'

const brick = (tag, name) => ({
  selector: `JSXOpeningElement[name.name='${tag}']`,
  message: `<${tag}> brut : passer par ${name} (components/ui/)`,
})
const RAW_TAGS = [
  brick('button', 'Button'),
  brick('table', 'le tableau commun'),
  brick('h1', 'PageHeader'),
  brick('textarea', 'Textarea'),
  brick('details', 'la section repliable'),
  {
    selector: "JSXOpeningElement[name.name='input'] > JSXAttribute[name.name='type'][value.value=/^(checkbox|radio)$/]",
    message: 'Case ou radio brute : passer par Checkbox ou RadioGroup (components/ui/)',
  },
]

export default defineConfig(
  { ignores: ['dist/**', 'dist-console/**', 'coverage/**', 'node_modules/**', 'public/**', 'public-console/**'] },
  {
    files: ['**/*.{ts,tsx}'],
    extends: [js.configs.recommended, tseslint.configs.recommended],
    plugins: { 'react-hooks': reactHooks },
    languageOptions: { globals: { ...globals.browser } },
    rules: {
      'react-hooks/rules-of-hooks': 'error',
      'react-hooks/exhaustive-deps': 'error',
      // Un nom en « _ » dit « volontairement inutilisé » (champ retiré d'un objet, paramètre imposé)
      '@typescript-eslint/no-unused-vars': ['error', { argsIgnorePattern: '^_', varsIgnorePattern: '^_', destructuredArrayIgnorePattern: '^_' }],
      // Typographie française : espaces insécables fines dans les textes, gabarits et expressions
      'no-irregular-whitespace': ['error', { skipStrings: true, skipTemplates: true, skipRegExps: true, skipJSXText: true, skipComments: true }],
    },
  },
  {
    // Balises brutes (0.7.1, lot 6 ; cahier des composants, § 6) : hors des briques communes,
    // un écran passe par components/ui/. La dette du 3 décembre est gelée dans
    // eslint-suppressions.json ; un fichier migré la retire (--prune-suppressions).
    files: ['src/**/*.tsx'],
    ignores: ['src/components/ui/**', 'src/**/*.test.tsx'],
    rules: {
      'no-restricted-syntax': ['error', ...RAW_TAGS],
    },
  },
  {
    files: ['**/*.{js,mjs}', '*.config.ts', 'scripts/**'],
    extends: [js.configs.recommended],
    languageOptions: { globals: { ...globals.node, ...globals.browser } },
  },
)
