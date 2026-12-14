# Prérequis techniques d'un projet

## Pourquoi les identifier tôt
Beaucoup de projets applicatifs échouent sur un détail d'infrastructure découvert tard : un
débit insuffisant sur un site, un certificat manquant, un flux bloqué, un serveur en fin de
support. Le responsable réseau et infrastructure les liste dès le cadrage, pas à la recette.

## La liste de contrôle de cadrage
- **Hébergement** : sur site, chez un hébergeur, en cloud ; qui l'exploite ?
- **Réseau** : sites concernés, débit et latence nécessaires, liens de secours.
- **Flux** : ports, protocoles, sens des échanges, interconnexions avec d'autres applications.
- **Identité** : annuaire, authentification unique, authentification multifacteur.
- **Postes** : système, navigateur, droits locaux, logiciel à déployer.
- **Sécurité** : exposition sur internet, certificats, chiffrement, journalisation.
- **Sauvegarde** : périmètre, fréquence, durée de conservation, test de restauration.
- **Supervision** : sondes, seuils, destinataires des alertes.
- **Support** : versions supportées, fin de vie annoncée de chaque composant.

## Les dépendances entre projets
Un projet applicatif dépend souvent d'un projet d'infrastructure : renouvellement d'un pare-feu,
migration d'annuaire, montée de débit. Ces dépendances se notent explicitement dans le planning.
Un retard d'infrastructure doit se voir sur tous les projets qui en dépendent.

## Connaître l'existant
L'ANSSI recommande de tenir à jour une cartographie du système d'information : matériels,
logiciels, architecture réseau et points d'accès vers l'extérieur. Sans elle, l'analyse des
prérequis repose sur la mémoire de quelques personnes.

## Le coût de l'infrastructure
Un prérequis a un coût : matériel, licences, temps d'ingénieur, abonnement. Il est chiffré et
rattaché au projet qui le rend nécessaire. Sinon, l'infrastructure paraît chère et les projets
paraissent bon marché.

## Signal d'alerte
Un projet qui atteint la recette sans avoir validé ses flux réseau, ses comptes de service et
sa sauvegarde a de fortes chances de glisser.

Sources : [2], [7]
