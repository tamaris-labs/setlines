# Redondance et continuité technique

## Partir des besoins métier
La redondance a un coût. Son niveau se décide à partir de deux durées fixées avec les métiers :
- la durée maximale d'interruption admissible (DMIA, souvent appelée RTO) ;
- la perte de données maximale admissible (PDMA, souvent appelée RPO).
Le guide du SGDSN pour réaliser un plan de continuité d'activité (édition 2013) propose de les
déduire d'un bilan d'impact : conséquences humaines, financières, juridiques, d'image, etc.

## Les niveaux de redondance
- **Composant** : double alimentation, disques en miroir, deux liens réseau.
- **Équipement** : deux pare-feux, deux cœurs de réseau, deux serveurs en grappe.
- **Site** : salle de secours, réplication vers un autre bâtiment ou un hébergeur.
- **Fournisseur** : deux opérateurs d'accès internet par des chemins physiques distincts.
Chaque niveau protège contre un type de panne. Aucun ne protège contre tout.

## Redondance n'est pas sauvegarde
Une réplication copie aussi les erreurs, les suppressions et le chiffrement par un rançongiciel.
Elle sert la disponibilité. La sauvegarde, elle, permet de revenir à un état antérieur. Les deux
sont nécessaires.

## Les points uniques de défaillance
Le responsable infrastructure recense les éléments dont la panne arrête un service : un
commutateur, un lien, un annuaire, une personne seule à connaître un système. La liste est
priorisée selon les services critiques et suivie comme un risque.

## Tester
Une redondance jamais testée est une hypothèse. Une coupure volontaire d'un lien ou d'un
équipement, planifiée, vérifie la reprise automatique. Le guide du SGDSN insiste sur des tests
et exercices périodiques du plan, suivis d'un retour d'expérience.

## Le constat dans les collectivités
La Cour des comptes a relevé en juin 2025 que peu de collectivités disposent de plans de
continuité et de reprise réellement opérationnels.

Sources : [1], [6], [8]
