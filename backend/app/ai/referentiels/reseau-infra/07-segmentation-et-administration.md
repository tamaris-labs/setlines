# Segmentation du réseau et administration sécurisée

## Pourquoi segmenter
Sur un réseau « à plat », un attaquant qui compromet un poste peut atteindre tous les serveurs.
La segmentation limite la propagation. L'ANSSI en fait une mesure d'hygiène de base.

## Découper par usage et par sensibilité
Des zones séparées, avec un filtrage entre elles :
- postes des utilisateurs ;
- serveurs internes, par niveau de sensibilité ;
- services exposés sur internet (zone démilitarisée) ;
- administration ;
- sauvegarde ;
- Wi-Fi invités, objets connectés, équipements techniques (vidéoprotection, bâtiments, téléphonie).
Les flux entre zones sont autorisés un par un, le reste est bloqué.

## Le Wi-Fi
L'ANSSI recommande de cloisonner le Wi-Fi du reste du système d'information et de le relier par
une passerelle maîtrisée. Pour les agents, une authentification par certificats est préférable
à une clé partagée. Le Wi-Fi public ou invité reste totalement séparé.

## Administrer de façon sécurisée
Repères tirés des recommandations de l'ANSSI :
- comptes d'administration distincts des comptes de bureautique ;
- pas de navigation internet ni de messagerie avec un compte d'administration ;
- postes ou environnements dédiés à l'administration ;
- réseau d'administration séparé, physiquement ou au minimum logiquement ;
- authentification forte pour les accès distants d'administration.
L'ANSSI a publié un guide dédié à l'administration sécurisée (édition d'octobre 2018).

## Les prestataires
Les accès des prestataires passent par un point contrôlé, nominatif et journalisé. Ils sont
ouverts pour une intervention, puis refermés. Un accès permanent non surveillé est un risque
majeur.

## Les mises à jour
Les équipements exposés sur internet sont corrigés en priorité. La Cour des comptes recommande
en 2025 d'accélérer la correction des systèmes critiques exposés.

## Dans un projet
Tout nouveau service se place dans une zone existante, avec sa matrice de flux. Créer une
exception « temporaire » sans date de fin est à proscrire.

Sources : [2], [3], [7], [8]
