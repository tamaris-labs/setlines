/**
 * Point d'entrée : la langue (et le dictionnaire anglais s'il le faut) est chargée avant les écrans,
 * dont certains textes se calculent au chargement de leur module (lot PE, rc.20).
 */
import { loadLang } from './lib/i18n'
import './styles/fonts'
import './styles/index.css'
import './styles/scroll-fade.css'

void loadLang().then(() => import('./start'))
