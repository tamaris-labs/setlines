# DNS et noms de domaine

## Un service discret et critique
Sans résolution de noms, presque plus rien ne fonctionne. C'est aussi une cible : l'ANSSI consacre un guide
à l'architecture de ces services et un autre aux noms de domaine, qui en est le préalable.

## Séparer les rôles
Le guide alerte sur la mutualisation : utiliser les mêmes moyens pour le DNS interne et pour
l'interconnexion à Internet peut élargir la surface d'attaque. Autant que possible, le service qui répond à
l'extérieur est distinct de celui qui résout pour les postes.

## Les noms de domaine
Un nom de domaine expiré ou détourné peut couper un service ou le faire usurper. Repères :
- un titulaire qui est l'organisation, pas une personne ni un prestataire ;
- un renouvellement suivi, avec plusieurs contacts ;
- un accès au bureau d'enregistrement protégé par une authentification forte ;
- l'inventaire de tous les noms détenus.

## Dans un projet
Un changement de messagerie, d'hébergement ou de site passe par le DNS. La durée de mise en cache se réduit
quelques jours avant la bascule, pour pouvoir revenir vite en arrière. Une migration de site oublie souvent
les enregistrements de courriel : à inscrire à la recette.

Sources : [7], [8]
