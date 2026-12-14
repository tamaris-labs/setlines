# Sécurité de Setlines

*[English version](SECURITY.en.md)*

Setlines existe en deux éditions construites du même code : le **socle**, sous licence EUPL 1.2,
et la **version Pro**. Cette politique vaut pour les deux.

## Signaler une vulnérabilité

Écrivez à **contact@setlines.fr**, objet « Sécurité ». Ne publiez pas le détail ailleurs (issue,
forum, réseau social) avant la correction. Indiquez :

- la version et l'édition (pied de page de l'application, ou fichiers `VERSION` et `MANIFESTE`
  du kit) et l'instance concernée (démonstration, essai, kit installé chez vous) ;
- ce que vous avez observé et comment le reproduire ;
- ce que cela permet : lecture ou écriture hors de vos droits, accès d'une organisation à une
  autre, etc.

N'utilisez que vos propres comptes et des données de test. Ne cherchez pas à lire, modifier ou
supprimer les données d'autrui, ni à dégrader le service (déni de service, envois massifs).

## Ce qui suit

- Accusé de réception sous **5 jours ouvrés**.
- Évaluation et calendrier de correction sous 15 jours ouvrés ; une faille **critique est
  corrigée sous 30 jours**, dans une version publiée dès qu'elle est prête.
- Les correctifs de sécurité sont publiés **le même jour pour le socle et la version Pro** : un
  correctif en sources publiques révélerait la faille aux autres.
- Les détenteurs d'un kit sont prévenus de la version qui corrige, avec la marche à suivre.
- Un **avis public** est publié après la correction, en accord avec vous ; votre nom est cité si
  vous le souhaitez.
- Une vulnérabilité activement exploitée est signalée aux autorités dans les délais du règlement
  européen sur la cyber-résilience (obligation de signalement en vigueur depuis le
  11 septembre 2026).

## Versions suivies

- **Socle** : la dernière version publiée reçoit les correctifs. Mettez votre kit à jour avant de
  signaler (`docs/installation.md`, « Mettre à jour »).
- **Version Pro** : au moins **cinq ans de correctifs de sécurité**, sur la dernière version ; le
  passage à la dernière version est gratuit pendant cette période. La date de fin est annoncée à
  l'achat et inscrite dans la licence (« mises à jour de sécurité jusqu'au… », Réglages ›
  Fonctions, carte « Version Pro ») ; un avis est donné à son approche.

## Vérifier un kit

Chaque kit, socle ou Pro, est signé par l'éditeur (Ed25519, même clé) : voir le `LISEZMOI.md` du
kit, « Vérifier le kit ». N'installez pas un kit dont la signature ne se vérifie pas, et
signalez-le. Une licence de la version Pro est elle aussi signée et vérifiée sur place, sans
connexion à Internet : un fichier modifié est refusé.
