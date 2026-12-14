# Brancher Entra ID par SCIM (version Pro, 0.6.1)

Pour l'administration de l'organisation et son service informatique. SCIM permet à l'annuaire de
**créer les comptes, les désactiver au départ d'une personne et les ranger par groupes**, sans
attendre qu'elle se connecte. Il faut la licence Pro (fonction « scim ») ; sans elle, l'adresse
répond « introuvable ».

Sans SCIM (version de base), l'annuaire reste maître autrement : groupes lus à chaque connexion et
session bornée à 12 heures par défaut (Réglages › Connexion, bouton « Groupes » d'un fournisseur).

## 1. Dans Setlines

1. Réglages › Connexion : déclarer le fournisseur Entra ID (connexion unique), avec les domaines
   acceptés. Les comptes créés par l'annuaire prennent le type du fournisseur (membre, invité ou
   prestataire d'une entreprise) et doivent avoir une adresse d'un domaine accepté.
2. Bouton « Groupes » du fournisseur : relier chaque groupe utile (identifiant d'objet Entra) à un
   rôle sur l'organisation ou à une équipe. Un groupe non relié ne donne rien.
3. Carte « Annuaire (SCIM) » : créer un jeton pour ce fournisseur. Le copier tout de suite : il ne
   s'affiche plus. Il expire au bout d'un an (deux au plus) ; on peut le borner aux réseaux
   d'Entra (« Réseaux permis »).

## 2. Dans Entra ID

Application d'entreprise › Approvisionnement › Automatique :

- **URL du locataire** : l'adresse affichée par la carte (`https://<votre setlines>/api/scim/v2`) ;
- **Jeton secret** : le jeton copié ; « Tester la connexion » doit réussir ;
- Correspondances : garder celles par défaut (userPrincipalName ou mail → `userName`, objectId →
  `externalId`, displayName, `active`) ; pour les groupes, displayName et objectId → `externalId`.
  Les autres attributs sont ignorés.

## 3. Ce que l'annuaire peut faire, et ce qu'il ne peut pas

- Créer un compte, changer le nom ou l'adresse, désactiver (désactivation ou suppression dans
  Entra). La désactivation ferme les sessions, les jetons d'API et les accès des assistants ;
  rien de ce que la personne a fait n'est effacé. L'effacement reste un geste de l'administration.
- Une personne se retrouve par son identifiant d'annuaire, jamais par son adresse : changer une
  adresse ne fusionne pas deux personnes (refus si l'adresse est déjà prise).
- Une personne présente dans une autre organisation garde son nom et son adresse.
- Les groupes ne donnent que ce que la correspondance relie, jamais ce qui a été donné à la main,
  jamais le retrait de la dernière administration.
- Chaque geste est au journal de l'organisation (« Annuaire Microsoft (SCIM) : … »).

## 4. En cas de doute

- Révoquer le jeton (carte « Annuaire (SCIM) ») coupe l'annuaire tout de suite ; les comptes
  restent tels quels.
- « Introuvable » : licence absente ou sans la fonction « scim ». « Appel hors des réseaux
  permis » : revoir les réseaux du jeton.
