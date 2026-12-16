/**
 * Détails de l'import budgétaire, traduits (1.1.7) : le serveur les écrit en français, certains
 * avec une valeur prise dans le fichier (un nom, une ligne, un montant). Un texte connu se
 * traduit tel quel ; sinon on cherche son gabarit ci-dessous, on en retire les valeurs et on
 * traduit le gabarit. Ce qui n'est reconnu nulle part reste en français.
 */
import { lang, tr } from '../../lib/i18n'

/** Gabarits des messages du serveur (`backend/app/budget/budget_import.py`, `import_read.py`, `credits.py`) */
const TEMPLATES = [
  'Projet « {name} » introuvable',
  'Plusieurs projets s’appellent « {name} » : renommez-en un',
  'Fournisseur « {name} » inconnu : créez-le dans Achats, puis réimportez',
  'Marché « {reference} » inconnu : créez-le dans Achats, puis réimportez',
  'Référence trop longue ({n} caractères) : {max} caractères au plus',
  'Référence déjà vue ligne {row}',
  'Imputation illisible : « {code} »',
  'Sa ligne {ref} est refusée',
  'Ligne {ref} inconnue',
  'Sa commande {ref} est refusée',
  'Commande {ref} inconnue',
  'Déjà facturé {amount} : la commande ne peut pas descendre en dessous',
  'Dépasse le reste de la commande ({amount})',
  'TVA illisible (« {value} ») : un taux en %, par exemple 5,5 % ou 20',
  'Colonne « {column} » : formule sans valeur calculée ; ouvrez et enregistrez le fichier dans Excel, puis réessayez',
  'Commande soldée ou annulée : seule la date de paiement de ses factures peut changer ({fields}) ; rouvrez-la d’abord',
  'La commande dépasse de {amount} le disponible de la ligne « {label} »',
  'La ligne « {label} » passe de {amount} sous ses commandes engagées',
  'Mis à jour : {fields}',
  'Exercice {year}',
  'exercice {year}',
]

/** Le serveur écrit l'apostrophe droite, l'interface la typographique */
const plain = (s: string) => s.replace(/’/g, "'")

const PATTERNS = TEMPLATES.map((template) => {
  const names: string[] = []
  const source = plain(template)
    .split(/(\{\w+\})/)
    .map((part) => {
      const name = /^\{(\w+)\}$/.exec(part)?.[1]
      if (!name) return part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
      names.push(name)
      return '([^;]+?)' // une valeur ne porte pas « ; », qui sépare les parties d’un détail
    })
    .join('')
  return { template, names, re: new RegExp(`^${source}$`) }
})

/** Liste de champs (« libellé, montant ») : chaque nom traduit */
const fieldList = (text: string) => text.split(', ').map((f) => tr(f)).join(', ')

function one(text: string): string | null {
  for (const { template, names, re } of PATTERNS) {
    const m = re.exec(plain(text))
    if (!m) continue
    const vars = Object.fromEntries(names.map((n, i) => [n, n === 'fields' ? fieldList(m[i + 1]) : m[i + 1]]))
    return tr(template, vars)
  }
  return null
}

/** Un détail de l'import (refus, mise à jour, avertissement), dans la langue de l'interface */
export function importDetail(text: string): string {
  const whole = one(text)
  if (whole !== null) return whole
  if (!text.includes(' ; ')) return tr(text)
  return text.split(' ; ').map((part) => one(part) ?? tr(part)).join(lang() === 'en' ? '; ' : ' ; ')
}
