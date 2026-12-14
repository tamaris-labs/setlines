# Configuration des commutateurs

## Pourquoi s'y intéresser
Le commutateur de desserte est le premier équipement que rencontre un poste. Une configuration par défaut
laisse souvent des portes ouvertes. L'ANSSI publie une note technique sur ces commutateurs, qui aide les
administrateurs sans être un guide de configuration propre à un constructeur.

## Les mesures qui reviennent
- désactiver les ports inutilisés : une prise libre est un point d'entrée ;
- authentifier les équipements sur les ports, ou à défaut limiter le nombre d'adresses matérielles par port ;
- placer les réseaux virtuels inutilisés et le réseau natif hors d'usage ;
- confier le passage d'un réseau virtuel à un autre à un équipement de niveau 3 qui filtre ;
- désactiver les services et protocoles inutiles, et n'administrer qu'en protocoles chiffrés ;
- protéger les mécanismes de topologie contre les annonces d'un équipement malveillant.

## L'homogénéité
Un parc hétérogène, configuré à la main au fil des années, finit par ne plus être maîtrisé. Un modèle de
configuration par type de site, versionné, puis une comparaison régulière avec la configuration réelle,
évitent la dérive.

## La fin de vie
Un commutateur qui ne reçoit plus de mises à jour reste en service longtemps, car il fonctionne. Son
remplacement se planifie à partir des dates de fin de support annoncées par le constructeur, et non à la panne.

## Dans un projet
- exiger au marché des équipements gérables, documentés, avec une durée de support annoncée ;
- livrer les modèles de configuration et les sauvegardes de configuration avec l'installation ;
- vérifier en recette un échantillon de ports : désactivés, authentifiés, dans la bonne zone ;
- prévoir le renouvellement du parc par vagues dans le portefeuille.

Sources : [15]
