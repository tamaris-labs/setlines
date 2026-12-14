# Sauvegardes, reprise et continuité d'activité

## Deux plans à ne pas confondre
Le plan de continuité d'activité (PCA) dit comment l'organisation continue de servir pendant une
perturbation, y compris en mode dégradé, sur papier si besoin. Le plan de reprise (PRA) dit comment le
système d'information est reconstruit et dans quel ordre. Le SGDSN propose un guide en ligne de la
continuité d'activité, utilisable par une collectivité comme par une entreprise.

## Deux chiffres à fixer avec les métiers
- la durée d'interruption admissible pour chaque service ;
- la perte de données admissible, c'est-à-dire l'ancienneté maximale de la dernière sauvegarde utilisable.

Ces deux valeurs décident de l'architecture et du coût : elles se négocient, elles ne se devinent pas.

## Des sauvegardes qui résistent à une attaque
Le guide de l'ANSSI sur les fondamentaux de la sauvegarde insiste sur trois points : au moins une copie
déconnectée ou non modifiable, des comptes de sauvegarde séparés de l'administration courante, et des
restaurations réellement essayées. Un rançongiciel vise d'abord les sauvegardes accessibles depuis le réseau.

## Dans un projet
- inscrire la nouvelle application dans le plan de sauvegarde avant la mise en service ;
- vérifier ce que sauvegarde un service en ligne, et comment on récupère ses données ;
- faire une restauration d'essai complète dans la recette, chronométrée ;
- classer l'application dans l'ordre de redémarrage, avec ses dépendances (annuaire, réseau, DNS).

## Signal d'alerte
Personne ne sait dire quand a eu lieu la dernière restauration complète : le plan existe sur le papier
seulement.

Sources : [7], [17]
