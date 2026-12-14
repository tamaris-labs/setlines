# Sauvegarde : la règle 3-2-1 et ses compléments

## La règle 3-2-1
L'ANSSI reprend cette règle dans son guide sur la sauvegarde des systèmes d'information
(version 1.1, novembre 2025) :
- trois copies des données (la production et deux sauvegardes) ;
- deux supports différents ;
- une copie hors ligne.
La copie hors ligne est jugée indispensable face aux rançongiciels, même si elle est moins
fréquente que les autres. La bande magnétique y reste citée comme support efficace.

## Isoler l'infrastructure de sauvegarde
Repères du même guide :
- serveurs de sauvegarde cloisonnés, idéalement dans le système d'administration ;
- pas d'intégration au domaine d'annuaire de production ;
- stockage accessible seulement depuis les serveurs de sauvegarde ;
- comptes d'administration dédiés et nominatifs, rôles séparés ;
- un moyen d'isolement d'urgence prévu en cas d'attaque.

## Chiffrer et protéger
Les flux de sauvegarde sont chiffrés et authentifiés. Le niveau de protection des sauvegardes
est au moins celui de la production. La gestion des clés est prévue : une sauvegarde chiffrée
dont on a perdu la clé est inutilisable. Les supports en fin de vie sont effacés ou détruits.

## Restaurer, pas seulement sauvegarder
Une sauvegarde vaut ce que vaut sa restauration. Le guide recommande une procédure écrite,
testée régulièrement, et un ordre de restauration défini : annuaire, réseau, puis applications
selon leur criticité.

## Le lien avec les besoins métier
La stratégie de sauvegarde découle de la perte de données acceptable pour chaque application.
Selon l'ANSSI, si cette perte doit rester inférieure à 24 heures, la sauvegarde seule ne suffit
pas : il faut ajouter de la réplication.

## Dans un projet
Tout nouveau service entre dans le plan de sauvegarde avant sa mise en production. La recette
inclut une restauration réelle.

Sources : [1]
