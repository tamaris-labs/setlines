# Préparer le serveur

Ce guide dit ce qu'il faut avoir **avant** d'installer Setlines avec le kit. Il s'adresse à la
personne qui gère le serveur, ou à son prestataire. La dernière partie est une fiche d'une page à
lui remettre telle quelle.

Si vous n'avez ni serveur ni prestataire, demandez l'instance hébergée : il n'y a alors rien à
préparer.

## 1. La machine

- **Système** : Ubuntu 24.04 ou 26.04, ou Debian 12. Une machine neuve, sans autre service, est le
  plus simple. Windows seul ne convient pas : il faut une machine Linux (physique, virtuelle ou
  louée).
- **Place** : au moins 2 Go libres pour le kit et les images, plus la place des sauvegardes.
  Prévoyez 20 Go au total pour démarrer.
- **Processeur et mémoire** : 2 vCPU et 4 Go suffisent jusqu'à environ 1 000 inscrits (100
  personnes actives en même temps) ; 4 vCPU et 8 Go jusqu'à 2 000 ; au-delà, 6 à 8 vCPU (détail :
  [`installation.md`](installation.md), « Dimensionner selon le nombre de personnes »).
- **Heure juste** : l'heure de la machine doit être exacte (service de synchronisation actif).
  Une heure fausse casse les connexions et le rattachement à la console. Vérifier : `timedatectl`
  doit afficher `System clock synchronized: yes`.

## 2. Docker et les droits

- Installer Docker Engine (version 24 ou plus) et le module Compose v2, depuis le dépôt officiel
  de Docker.
- La personne qui lance l'installation doit pouvoir utiliser Docker sans `sudo` : l'ajouter au
  groupe `docker`, puis se déconnecter et se reconnecter.
- Vérifier : `docker version` et `docker compose version` répondent sans erreur.
- Installer `unzip` pour ouvrir le kit (absent d'un Ubuntu de base) : `sudo apt install unzip`.
  À défaut, `python3 -m zipfile -e setline-kit-VERSION.zip .` fait la même chose.

## 3. OpenSSL 3

Le kit a besoin d'OpenSSL 3 (signature des fichiers). Ubuntu 24.04 et plus, et Debian 12, l'ont.
Vérifier : `openssl version` doit afficher `OpenSSL 3…`. Avec Ubuntu 20.04, l'installation échoue.

## 4. Ports et réseau

- Ouvrir en entrée les ports **80** et **443** (TCP). Le port 80 sert à obtenir le certificat.
- Si un pare-feu protège la machine, ne laisser ouverts que 22 (administration), 80 et 443.
- La machine doit pouvoir **sortir** en HTTPS (port 443) : vers la console de l'éditeur si vous
  la rattachez, vers le service de certificats (Let's Encrypt), et vers le serveur de messagerie
  si les courriels partent par un service extérieur.
- Si la sortie passe par un proxy, le dire à l'installation : le rattachement à la console le
  demande.

## 5. Nom et DNS

- Choisir une adresse, par exemple `setlines.ma-commune.fr`.
- Créer chez l'hébergeur du nom de domaine un enregistrement **A** vers l'adresse IP publique de
  la machine (et **AAAA** si elle a une adresse IPv6).
- Attendre que le nom réponde (`nslookup setlines.ma-commune.fr`) avant d'installer : sinon le
  certificat Let's Encrypt ne sera pas obtenu.
- Sans nom de domaine, un **essai interne** reste possible avec l'adresse IP ou le nom de la
  machine. Le navigateur affichera un avertissement de certificat : c'est normal, et il se règle en
  important le fichier d'autorité fourni par le kit.

## 6. Un certificat

L'installation propose trois cas :

- **Let's Encrypt** (conseillé) : automatique, gratuit, si le nom est public et les ports 80 et 443
  ouverts.
- **Certificat du client** : vous fournissez `cert.pem` et `key.pem`. Prévoir leur renouvellement.
- **Certificat interne** : pour un réseau fermé ; chaque poste doit faire confiance au fichier
  d'autorité.

## 7. Lancer l'installation

Copier le kit sur la machine, le décompresser, puis :

```bash
sudo sh installer.sh
```

Le script pose les questions (adresse, essai ou production, certificat, administrateur,
courriel) et écrit la configuration. Il peut être relancé plus tard pour passer en production.

Pour une version suivante, sans console :

```bash
sudo python3 agent/setline-agent.py mettre-a-jour-kit setline-kit-X.zip
```

(`X` est le numéro de version du fichier reçu.)

## 8. À ranger avant la production

Deux secrets sont créés à l'installation : la clé de l'application (`SETLINE_SECRET_KEY`) et la
phrase des sauvegardes (`BACKUP_PASSPHRASE`). **Sans elles, les sauvegardes sont inutilisables.**
Les ranger dans un coffre, à part du serveur. En essai, ce n'est pas obligatoire ; en production,
l'installation le fait confirmer.

Prévoir aussi qu'une copie des sauvegardes sorte du serveur (autre machine ou stockage extérieur).

---

# Fiche pour le prestataire (une page)

**Objet** : préparer un serveur pour Setlines, outil de gestion de projets. Merci de nous
confirmer chaque ligne.

| À faire | Fait |
|---|---|
| Machine Linux : Ubuntu 24.04 ou 26.04, ou Debian 12 ; 2 vCPU, 4 Go de mémoire (4 vCPU, 8 Go au-delà de 1 000 inscrits), 20 Go de disque, dont 2 Go libres au minimum | |
| Heure synchronisée (`timedatectl` : synchronized yes) | |
| Docker Engine 24 ou plus et Compose v2 installés | |
| Un compte d'administration dans le groupe `docker` (utilisation sans `sudo`) | |
| `openssl version` affiche OpenSSL 3 | |
| `unzip` installé (`sudo apt install unzip`) | |
| Ports 80 et 443 ouverts en entrée depuis Internet | |
| Sortie HTTPS (443) autorisée, ou proxy à nous indiquer | |
| Nom de domaine choisi (ex. `setlines.ma-commune.fr`) avec enregistrement A (et AAAA) vers la machine | |
| Compte de messagerie d'envoi : serveur, port, identifiant, mode (STARTTLS ou SSL) | |
| Un lieu de copie des sauvegardes hors du serveur | |
| Un coffre pour ranger deux secrets à la fin de l'installation | |

**Ce que vous nous remettez** : l'accès à la machine pour l'installation (ou une visio), le nom
choisi, et les réglages de messagerie.

**Ce que nous ne demandons pas** : aucun accès aux données de l'organisation une fois installé.

**Installation** : décompresser le kit, lancer `sudo sh installer.sh` et répondre aux questions.
**Mise à jour** : `sudo python3 agent/setline-agent.py mettre-a-jour-kit setline-kit-X.zip`.
