# Contrôler l'accès au réseau local : 802.1X

## Le problème
Une prise réseau libre dans une salle de réunion ne doit pas donner accès au réseau interne. Le protocole
802.1X demande à un équipement de s'authentifier avant d'obtenir l'accès au réseau local, filaire ou sans
fil. L'ANSSI y a consacré un guide.

## Ce que cela demande
- une base de comptes et, de préférence, des certificats pour les équipements ;
- des commutateurs et des bornes qui le prennent en charge ;
- un serveur d'authentification disponible : s'il tombe, plus personne ne se connecte ;
- une réponse pour ce qui ne sait pas s'authentifier (imprimantes, équipements anciens), isolé dans une
  zone à part.

## Le déployer sans casser
Un déploiement progressif réduit le risque : inventaire, mode observation, puis un site ou un étage pilote
avant de généraliser. La charge se trouve surtout dans l'inventaire des équipements et le support des
premiers jours, rarement dans la configuration.

## Dans un projet
Il dépend d'autres chantiers : gestion des certificats, annuaire, renouvellement des commutateurs. Ces
dépendances sont à inscrire au planning, avec un porteur pour chacune.

Sources : [5]
