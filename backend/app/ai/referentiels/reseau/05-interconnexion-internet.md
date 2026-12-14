# Relier le système d'information à Internet

## Une passerelle maîtrisée
L'ANSSI consacre un guide à cette interconnexion, dans les deux sens : flux entrants et sortants. Les postes
et les serveurs internes ne sortent pas directement : les flux passent par une passerelle où ils sont
filtrés et journalisés. Les services exposés restent dans une zone à part.

## Les liens opérateurs
Un lien unique est un point de panne pour tout le site, téléphonie et applications hébergées comprises. Le
secours n'a de sens que si les deux liens n'empruntent pas les mêmes chemins physiques, ce qui se demande à
l'opérateur et s'écrit au contrat. Un secours jamais essayé n'en est pas un : prévoir une coupure d'essai.

## Délais
Les délais de livraison d'un lien opérateur sont difficiles à tenir, surtout quand des travaux de génie
civil sont nécessaires. Ils se commandent tôt, avec une marge, et se suivent comme un jalon protégé.

## Dans un projet
- le dimensionnement part des usages à venir, hébergement externe compris ;
- l'accès à distance a son propre point d'entrée, avec une authentification forte ;
- la bascule se fait avec un plan de retour arrière et une fenêtre annoncée.

Sources : [6], [10]
