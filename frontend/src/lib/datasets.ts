/**
 * Jeux d'exemple proposés à un essai (0.2.5), dans l'ordre de la liste. Même liste que le
 * registre du serveur (`backend/app/organisation/sample_data.py`, `DATASETS`). La démonstration publique garde
 * ses propres jeux.
 */
export const DATASETS = [
  { id: 'service', label: 'Service numérique', detail: 'Service numérique : petite équipe, projets, sprints' },
  { id: 'commune', label: 'Commune', detail: 'Commune : directions, portefeuille, arbitrage, instances' },
  { id: 'commune-enrichie', label: 'Commune enrichie', detail: 'Commune enrichie : la commune, plus inclusion, sobriété numérique, IA, cartographie' },
  { id: 'petite-commune', label: 'Petite commune', detail: 'Petite commune : moins de 5 000 habitants, Suite territoriale' },
  { id: 'metropole', label: 'Métropole', detail: 'Métropole : DSI mutualisée en pôles, grands programmes, communes membres' },
  { id: 'entreprise', label: 'Entreprise', detail: 'Entreprise : filiales, projets clients, marge, temps facturables' },
  { id: 'entreprise-en', label: 'Entreprise (anglais)', detail: 'Entreprise en anglais : la même entreprise, textes et personnes en anglais' },
  { id: 'artisan', label: 'Artisan', detail: 'Artisan : trois personnes, chantiers et interventions' },
] as const

export type DatasetId = (typeof DATASETS)[number]['id']
