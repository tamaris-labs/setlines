# Gestion des vulnérabilités et des correctifs

## Le constat
Une grande partie des attaques réussies exploite une faille connue, pour laquelle un correctif existait.
Le CERT-FR, rattaché à l'ANSSI, publie des avis (failles et moyens de s'en prémunir) et des alertes (failles
exploitées, danger immédiat). Il rappelle régulièrement deux points : corriger vite ce qui est exposé sur
Internet, et vérifier qu'une faille n'a pas déjà été exploitée avant la correction.

## Un processus, pas une course
- un inventaire à jour des logiciels et équipements, sans lequel on ne sait pas qui est concerné ;
- une veille sur les avis de l'éditeur et du CERT-FR ;
- un tri par exposition et par gravité, avec des délais cibles par catégorie ;
- un essai sur un périmètre restreint, puis un déploiement suivi ;
- une mesure régulière de ce qui reste non corrigé.

## Les cas difficiles
Logiciel métier figé sur une ancienne version, équipement dont le constructeur ne livre plus rien,
application dont le prestataire facture chaque mise à jour : ce sont des risques à porter au registre et à
faire arbitrer, avec une mesure compensatoire (isolement, filtrage) et une date de sortie. La cartographie
du système d'information, pour laquelle l'ANSSI propose une démarche en cinq étapes, aide à les repérer.

## Dans un projet
- exiger au marché la fourniture des correctifs pendant toute la durée du contrat, et leur délai ;
- prévoir au planning d'exploitation des fenêtres de maintenance récurrentes ;
- refuser une mise en service sur une version déjà en fin de support ;
- budgéter les montées de version : elles ne sont jamais gratuites.

Sources : [13], [14]
